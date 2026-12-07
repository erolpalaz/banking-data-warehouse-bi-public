# Hafta 2 / Gün 1 — Uygulama ve Doğrulama Durumu

**Gün 1 kapandı.** Gün 2 öncesindeki tekrar doğrulamada iki Compose servisi sağlıklıydı. Ayrılmış test veritabanında 30 testin tamamı 76,148 saniyede geçti. Aşağıda ilk teslim sırasındaki gözlemler korunmuştur.

## Yapılanlar

- Modüler Python paketi, komut satırı arayüzü ve environment tabanlı bağlantı.
- PostgreSQL raw/audit için iki checksum-korumalı migration; stg/dw/mart ad alanları.
- Tam kaynak dosyası ve satırların saklandığı append-only raw modeli.
- Aynı veri tekrar yüklendiğinde çoğalmayı önleyen, değişiklikte yeni revizyon
  gerektiren transaction/advisory-lock yaklaşımı.
- İş günü ve bilgi kesim zamanı ayrılmış as-of kaynak snapshot sorgusu.
- İki günlük küçük, açıkça sentetik smoke-test fixture'ı.
- Normal ve izole test PostgreSQL için Docker Compose tanımı.
- Windows ve Linux kurulum, test ve örnek yükleme yönergeleri.
- Hafta 1 sözleşme kontrolüne ek olarak 14 birim/syntax testi ve 13 PostgreSQL
  entegrasyon testi.
- Eski .env.example'daki 25.000 müşteri/24 ay varsayımları Gün 5'in
  1.000 müşteri/6 ay ve 104729 seed sözleşmesiyle hizalandı.

## Gözlemlenen kanıt

| Kontrol | Sonuç |
|---|---|
| Python paket kurulumu | Python 3.12.14 üzerinde başarılı |
| Hafta 1 YAML çapraz referans kontrolü | Başarılı |
| Birim + config + SQL syntax + önceki sözleşme testleri | 17 geçti |
| Canlı PostgreSQL entegrasyon testleri | 13 atlandı; çalıştırılmadı |
| Docker Compose çalıştırma/healthcheck | Docker yok; çalıştırılmadı |
| SQL migration ve trigger'ın gerçek PostgreSQL üzerinde çalışması | Doğrulanmadı |
| Gerçek veri/kapsamlı sentetik üretim/KPI sonuçları | Yapılmadı |

Yerel test sunucusu için yapılan yardımcı paket denemesi sistem kullanıcısı
oluşturma adımında başarısız oldu. Bu yetki sınırı aşılmadı; yardımcı sunucu
paketi proje bağımlılıklarına eklenmedi.

## İlk teslimdeki kapanış koşulu

PostgreSQL erişimi bulunan ortamda `scripts/run_tests.py --integration`
çalıştırılacak; tüm 30 test geçecek ve atlanan test kalmayacak. Migration,
eşzamanlı tekrar yükleme, rollback, immutable raw, revizyon ve bilgi kesim zamanı
testleri geçmeden Gün 1 tamamlandı denmeyecek. Bu nedenle **Gün 2 başlamadı**.

## Öğrenme özeti

Bir hesabın bugünkü bilgisi geçen ayın raporunun kaynağı değildir. O günün kaynak
görüntüsünü ve hangi tarihte sisteme geldiğini korumak, banka raporunun
“bu sonuç o tarihte hangi bilgiyle hesaplandı?” sorusuna cevap vermesini sağlar.
Bu çalışma veri mühendisliği yanında BI mutabakatı ve iş analizi izlenebilirliği
için de temeldir.

English: “I implemented a versioned raw-ingestion foundation. Unit and syntax
checks pass, but PostgreSQL integration tests are still pending. I do not
claim that the live pipeline has been validated.”
