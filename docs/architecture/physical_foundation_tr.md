# Hafta 2 / Gün 1 — Fiziksel Temel ve Kaynak Tarihçesi

## Günün kapsamı

Bu adım PostgreSQL'de raw/audit temelini ve Python yükleyicisini uygular.
11 dimension ve 7 fact'in fiziksel tablolarının tamamı bu günün teslimatı değildir:
önce ham kaynağın kaybolmadığı, çoğalmadığı ve tarihçesinin korunduğu kanıtlanmalıdır.
Gün 1'de `stg`, `dw`, `mart` şemaları boş ad alanları olarak ayrıldı. Gün 4'te `003_typed_staging.sql` ile tipli staging ve karantina tabloları eklendi.

| Nesne | Grain / rol | Koruma |
|---|---|---|
| `audit.schema_migration` | Migration dosyası | SHA-256 değişmiş uygulanmış migration reddedilir |
| `audit.pipeline_run` | Yükleme denemesi | Başlangıç, bitiş, durum, satır sayısı, hassas içerik taşımayan hata sınıfı |
| `raw.snapshot` | Kaynak + veri seti + çekim günü + revizyon | Dosyanın tam byte içeriği/hash'i; eski revizyon silinmez |
| `raw.source_record` | Snapshot + dosya kayıt sırası | Payload text/JSONB; business duplicate raw katmanda korunur |
| `audit.snapshot_inventory` | Snapshot | Sonuçların okunabilir teknik envanteri |
| `raw.snapshot_as_of` | Sorgu fonksiyonu | Tam gün eşlemesi + isteğe bağlı bilginin sisteme geldiği zaman sınırı |

## Neden JSONB ve kaynak byte içeriği birlikte?

JSONB sorgulamayı kolaylaştırır ancak özgün boşlukları/anahtar sırasını korumak için
tasarlanmamıştır. Bu nedenle `source_bytes` tam dosyayı, `payload_text` satır
metnini, JSONB ise sorgulanabilir gösterimini saklar. Python float üzerinden
yeniden serileştirme yapılmaz; para değeri metni doğrudan PostgreSQL JSONB'ye
gönderilir. Satır sonu byte'larının kanıtı satır hash'inde değil dosya byte/hash'inde
korunur. MVP dosya boyutu 10 MiB ile sınırlandırılmıştır; streaming/COPY sonraki
performans adımıdır.

## Tekrar yükleme ve düzeltme

1. Her deneme audit'te RUNNING ile başlar.
2. Aynı kaynak/veri seti/gün için transaction advisory lock alınır.
3. Aynı revizyon ve aynı dosya SHA-256 varsa REPLAYED; ham kayıt eklenmez.
4. Aynı revizyonun içeriği farklıysa FAILED; önceki snapshot değişmez.
5. Düzeltme mevcut en yüksek revizyon + 1 ile yüklenir.
6. Snapshot, satırlar, satır mutabakatı ve SUCCEEDED sonucu tek transaction içinde
   yazılır. Hata halinde raw değişiklikleri rollback edilir; FAILED ayrıca kaydedilir.

Bu davranışların **entegrasyon testleri yazıldı, henüz gerçek PostgreSQL üzerinde
çalıştırılamadı**. Sunucu bağlantısının kopması veya sürecin öldürülmesi durumunda
RUNNING audit kaydı kalabilir. Bunları otomatik başarılı sayan mekanizma yoktur;
ileride zaman aşımı/yeniden deneme yöneticisi eklenecektir.

## İki ayrı zaman kavramı

- `source_extract_date`: Kaynağın hangi iş gününün tam görüntüsü olduğu.
- `completed_at`: Bu görüntünün yüklemesinin sistemde tamamlandığı zaman.

Örneğin 1 Ocak görüntüsü 3 Ocak'ta düzeltilirse, bugünkü bilgiyle 1 Ocak raporu
revizyon 2'yi kullanabilir. 2 Ocak'ta bilinen bilgiyle tekrar üretim için
`p_known_at` verilerek revizyon 1 seçilir. Kaynak geçmişi sonradan tahmin edilmez:
yüklenen dosyanın gerçekten belirtilen günün görüntüsü olması upstream
sorumluluğudur. Bu, olayın gerçek dünyadaki geçerlilik zamanı için tam bitemporal
SCD motoru değildir; ilk sürümde günlük kaynak snapshot ve yükleme zamanı sağlar.

Eksik gün sessizce son kayıtla doldurulmaz. Var olan ama sıfır satırlı snapshot
ile hiç yüklenmemiş gün farklı durumlardır.

## Güvenlik ve veri kalitesi sınırları

- Kodda parola yoktur; bağlantı bilgisi `.env`/environment üzerinden gelir.
- SQL değerleri parametrelidir; payload SQL metnine eklenmez.
- Raw UPDATE/DELETE/TRUNCATE trigger ile engellenir. Veritabanı sahibi/superuser
  bu korumayı kaldırabilir; bu düzenleme yöneticiye karşı değiştirilemez arşiv değildir.
- Compose yalnızca localhost portuna bağlanır. Varsayılan PostgreSQL container
  kullanıcısı geliştirme yöneticisidir; üretim için ayrı least-privilege roller,
  TLS, secret manager ve yedekleme zorunludur.
- Transport denetimi JSONL syntax/UTF-8/object/duplicate-key/non-finite değerleri
  kontrol eder. Geçersiz business key, null, tutar, tarihler ve yinelenen iş
  kayıtları raw'dan sessizce atılmaz; staging/karantina aşamasında incelenecektir.
- Bozuk JSONL dosyası yüklenmez; dosya caller tarafında kalır ve audit denemesi
  başarısız kaydedilir. Henüz kalıcı bir reddedilen-dosya arşivi uygulanmadı.

## Teknik dayanaklar

- [PostgreSQL trigger davranışı](https://www.postgresql.org/docs/16/sql-createtrigger.html)
- [Psycopg transaction ve rollback](https://www.psycopg.org/psycopg3/docs/basic/transactions.html)
- [Docker Compose environment interpolation](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)

İnceleme tarihi: 30 Ekim 2026. Syntax parser sonuçları sunucu testinin yerine geçmez.
