# Project Status

## Current stage

<!-- status-sync:start -->
**Tamamlandı — v1.0 (Bakım modu)** *(Güncelleme: 2026-12-14 · Son migrasyon: `047_sector_trusted_observations.sql`, toplam 46 migrasyon, 10 dbt modeli, 26 tekil dbt testi.)*

11 boyut (para birimi, sentetik tarih, kanal, işlem türü, ürün, şube, müşteri, hesap, kredi, kalite kuralı ve gösterge tanımı), 7 fact tablosu (`fact_fx_rate_daily`, `fact_account_balance_daily`, `fact_transaction`, `fact_loan_snapshot_monthly`, `fact_loan_payment_allocation`, `fact_external_indicator_observation`, `fact_data_quality_result`), 10 dbt KPI görünümü (`KPI-001`–`KPI-010`), staging–fact (`REC-002`–`REC-005`) ile 10/10 fact–mart (`REC-006`) mutabakatları tamamlandı. Altı sentetik mart için çapraz kaynak yayın kararı ve son güvenilir sürüm bağlantısı var (sektör, kanal benimseme, müşteri aktivitesi, kredi portföyü kalitesi, yönetici KPI ve şube performansının finansal kısmı). Şube yayını bloke olduğunda KPI-010, engelleyici kalite sonucunu göstermeye devam eder. Power BI proje dosyaları yönetici yayın durumunu kaynak çifti düzeyinde rapora bağlar. REC-007 yayın durumu için iki sentetik satır açık Power BI Desktop modelinde SQL ve DAX arasında altı alanın tamamında eşleşti. Desktop yenilemesi ve iki görsel satır kullanıcı tarafından doğrulandı. KPI-001 Toplam Mevduat son güvenilir bakiye snapshot'ına bağlı. İki sentetik senaryoda Desktop tablosu ve SQL/DAX mutabakatı ilk blokta boş tutarı, sonraki blokta 125,10 TRY tutarını doğruladı. KPI-002 Brüt Kredi Bakiyesi son güvenilir ay sonu kredi snapshot'ına bağlı. İzole SQL ve yenilenen Desktop modeli iki sentetik satırın beş alanında eşleşti. Rapor tablosu ilk blokta boş tutarı ve sonraki blokta 275,25 TRY tutarını gösterdi. KPI-003 Kredi/Mevduat Oranı aynı kaynak çifti ve güvenilir ay sonunun iki tutarını kullanır. Yenilenen Desktop modeli ve izole SQL altı sentetik senaryoda eşleşti. Sonraki blokta rapor %137,63 gösterdi. İlk blokta, eksik tutarda, ay sonu uyuşmazlığında ve sıfır mevduatta oran boş. KPI-004 PAR30, son güvenilir ay sonu kredi snapshot'ındaki en az 30 gün gecikmiş aktif, terkin edilmemiş kredilerin kalan anaparasını brüt kredi bakiyesine böler. İzole SQL ve yenilenen Desktop DAX motoru üç sentetik senaryoda eşleşti. İlk blokta oran boş, 31 Ekim 2025 için %0 ve 30 Kasım 2025 için %25 görüldü. KPI-005 NPL, son güvenilir ay sonu kredi snapshot'ındaki en az 90 gün gecikmiş aktif, terkin edilmemiş kredilerin kalan anaparasını aynı portföyün brüt kredi bakiyesine böler. İzole SQL ve yenilenen Desktop DAX motoru üç sentetik senaryoda eşleşti. İlk blokta oran boş, güvenilir ekim portföyünde %0 ve kasım portföyünde %25 görüldü. KPI-006 Aktif Müşteri, banka kaynağı başına güvenilir işlem yüküne kadar olan kayıtları kullanır. Güvenilir tarih dahil son 30 takvim günündeki uygun ve o tarihe kadar ters çevrilmemiş işlemlerin tekil müşterilerini sayar. İzole SQL ve yenilenen Power BI Desktop üç sentetik satırda eşleşti. İlk blok boş, sonraki blokta önceki güvenilir değer 1, güvenilir işlem penceresinde uygun müşteri kalmadığında değer 0. KPI-007 Dijital İşlem Oranı, güvenilir kanal yayınının ay başından güvenilir tarihe kadarki uygun dijital işlemlerini tüm uygun işlemlere böler. Güvenilir tarihe kadar terslenen işlemler çıkarılır. Temiz kurulumda izole SQL ve yenilenen Desktop DAX beş sentetik satırda ve 45 alanda eşleşti. DAX sonucu ilk blokta boş, önceki güvenilir yayında %50, yalnızca dijital olmayan işlemde %0 ve sıfır paydada boş oran döndürdü.
KPI-008 Aylık Bakiye Büyümesi, aynı banka ve kur kaynağının güvenilir cari ay sonunu ve hemen önceki takvim ay sonunu ayrı mevduat ve kredi serilerinde karşılaştırır. İzole SQL ve yenilenen Power BI Desktop yedi sentetik satırda ve 91 alanda eşleşti. Sonraki blokta mevduat büyümesi %50, kredi büyümesi %25. Önceki bakiye eksik veya sıfırsa oran boş.
KPI-009 İşlem Adedi ve Tutarı, Kanal Benimseme raporunda güvenilir ay başından güvenilir tarihe kadar uygun, terslenmemiş işlemlerin adedini ve fact üzerindeki brüt TRY tutarlarının toplamını gösterir. İzole SQL ve yenilenen Power BI Desktop beş sentetik satırda ve 40 alanda eşleşti. İlk blokta iki ölçü boş, sonraki blokta önceki değerler korunur ve uygun işlem bulunmayan güvenilir yayında ikisi sıfırdır.
KPI-010 Veri Kalite Skoru, ayrı sentetik Veri Kalitesi sayfasında koşu ve veri seti başına dbt ağırlıklı skorunu, kural kararını ve varsa engelleyici kuralları gösterir. İzole SQL ve yenilenen Power BI Desktop beş sentetik koşuda ve 50 alanda eşleşti. Aynı %99,30 skorla hem BLOCKED hem WARN görüldü. Değerlendirme yoksa skor ve karar boş kaldı. KPI-010 ilk tam entegrasyonu 160/161 ve test düzeltmesinden sonraki odaklı koşu 1/1 sonuçlandı. KPI-010 kapanışında referans alınan hatasız tam entegrasyon kaydı KPI-009'a aitti.
Sentetik Şube Performansı sayfası, banka ve kur kaynağı çifti için son güvenilir finansal ay sonunun şube bazlı mevduat ve brüt kredi bakiyesini, son karar tarihini ve güncellik uyarısını gösterir. İzole SQL ve yenilenen Power BI Desktop üç sentetik satırda ve 33 alanda eşleşti. İlk blokta tutarlar boş, sonraki blokta 30 Kasım 2025 değerleri korundu. Çoklu kur kaynağı toplamları boş kaldı. Finansal veri uyarısı, güvenilir girdideki uyuşmazlığı şubede ölçü bulunmadığı durumdan ayırır. İzole entegrasyonda 161 test, ilk koşu ve iki odaklı tekrarın toplamında geçti. dbt 87/87 geçti.
Sentetik Kredi Portföyü Kalitesi sayfası, banka ve kur kaynağı çifti başına son karar ile güvenilir portföy ay sonunu ayrı gösterir. Brüt kredi bakiyesi, PAR30 ve NPL güvenilir kredi yükünden gelir. Son karar bloke ise güncellik uyarısı gösterilir. İzole SQL ve yenilenen Power BI Desktop üç sentetik satırda ve 42 alanda eşleşti. İlk blokta ölçüler boş kaldı. Sonraki blokta kasım ay sonu değerleri korundu ve NPL %25 görüldü.
Sentetik Sektör Karşılaştırması sayfası, makro ve sektör kaynağı çifti başına son kararı, güncellik uyarısını ve son PASS/WARN kararının sabitlediği gözlem revizyonlarını gösterir. İzole SQL ve yenilenen Power BI Desktop üç sentetik satırda ve 51 alanda eşleşti. Sonraki blokta makro 5,25 ve sektör 3,75 değerleri korundu. Bloke sektör revizyonu dışarıda kaldı.
Public 224e6f8 snapshot’ı Windows’ta ayrı klon, Python 3.12 ortamları ve boş postgres-test volume’ü ile yeniden üretildi. Tam entegrasyon 161/161, dbt 87/87 ve REC-007 hazırlık komutları 14/14 geçti. Yenilenen Desktop ile izole SQL 52 satırda, 486 alanda ve 16 toplam denetiminde eşleşti. Dört sentetik rapor ekran görüntüsü hazırlandı.
KPI-003 doğrulamasında izole SQL ile yenilenen Desktop DAX altı sentetik satır ve 54 alanda eşleşti. Filtreli rapor, 31 Aralık 2025 blokajında son güvenilir 30 Kasım kapanışının %137,63 oranını ve ilk bloktaki boş oranı gösterdi. İki yeni Desktop kopyasında ilk yenileme döngüsel başvuru hatası verdi; aynı dosyadaki ikinci yenileme iki kopyada da başarılı oldu. Tam entegrasyon paketi ve 181 günlük prova bu aşamada yeniden çalıştırılmadı.
Sonraki teşhiste Kanal Benimseme içe aktarması aynı PostgreSQL görünümünü doğrudan sorgulayacak şekilde güncellendi. İki temiz Desktop kopyası ilk yenilemede geçti. KPI-003 ve KPI-007 izole SQL ile eşleşti. Döngüsel başvurunun Power BI içindeki kök nedeni doğrulanmadı.

- **Son kaydedilen doğrulama (2026-12-08, `047_sector_trusted_observations.sql`):** İzole `postgres-test:55432` üzerinde tam entegrasyon paketi **161/161** (`0` atlama), dbt build **10 görünüm** ve **87/87 veri testi** geçti.
- **181 günlük prova kaydı:** 8 Aralık 2026’da boş test volume’ündeki WF-1 provası geçti. 181 günde 15 sentetik veri kümesinden 1.815 snapshot ve 368.369 raw satırı kabul edildi, karantina sıfır. Replay’de yeni raw veya boyut satırı oluşmadı. Yedi as-of sorgusunda eksik veya çoklu eşleşme bulunmadı.
- **Sıradaki adım:** Proje v1.0 tamamlandı (bakım modu). Sentetik raporu yerelde yeniden üretmek için kurulum kılavuzunu ve aşağıdaki KPI-003 vaka adımını izleyin.
<!-- status-sync:end -->

## Gösterge tanımı boyutu

- Migration 015, sözlükteki tanım alanlarını, ayrılmış üyeleri ve `btree_gist` tabanlı dönem çakışma engelini ekledi. `load-indicator` komutu iki dilli ad, kaynak, sıklık, birim ve toplama davranışını açıkça belirten tarihli YAML kataloğunu yayımlar. Gözlem kayıtlarından tanım türetilmez.
- İzole `postgres-test` / `55432` / `banking_dw_test` / `banking_test` üzerinde 4 odaklı test geçti. Geçmiş ve güncel replay'de sıfır yeni satır ve lineage korunumu, eşit tanımda sıfır sürüm, değişiklik gününde yarı açık dönem geçişi, tarih itibarıyla doğru sürüm, çakışma engeli ve başarısız partinin geri alınması doğrulandı.
- İnceleme düzeltmelerinden önce başlatılan tam entegrasyon paketinde 125 test 388,340 saniyede geçti. Atlanan veya başarısız test yoktu. Son değişiklikler aynı izole hedefteki 4 odaklı testle tekrar doğrulandı.
- Çevrimdışı koşumda 78 test geçti ve 48 entegrasyon testi opt-in kapalı olduğu için atlandı. İlk entegrasyon çağrısı, sistem Python'ında `psycopg` bulunmadığından başlamadı. Odaklı koşum proje sanal ortamıyla tamamlandı.
- WF-1'in önceki 15 kaynak ve 9 boyut yükleyicisine ilişkin kanıtı aşağıdadır. Bu aşamada 181 günlük prova yeniden çalıştırılmadı.

## Completed

- [x] Business problem approved
- [x] Target users approved
- [x] In-scope and out-of-scope boundaries approved
- [x] Initial management KPI set approved
- [x] Project charter created
- [x] Business requirements documented
- [x] User stories and acceptance criteria documented
- [x] Initial KPI catalogue created
- [x] Synthetic source-system inventory validated
- [x] Source grains and business keys defined
- [x] Conceptual business entities and relationships validated
- [x] Day 2 modelling decisions resolved
- [x] All initial KPIs traced to proposed source datasets
- [x] Day 2 completion report created
- [x] Fact and dimension tables approved
- [x] Fact grain and measure additivity defined
- [x] Business-key and surrogate-key strategy defined
- [x] Unknown and not-applicable members defined
- [x] Slowly Changing Dimension strategy approved
- [x] Conformed dimensions and warehouse bus matrix created
- [x] Analytical star schemas created
- [x] Dimensional data dictionary created
- [x] Machine-readable dimensional model contract created
- [x] KPI lineage mapped from source to analytical fact
- [x] Day 3 completion report created
- [x] Data-quality dimensions and severity levels defined
- [x] Data-quality score and non-masking rule defined
- [x] Source, reference, warehouse and freshness rules catalogued
- [x] Source-to-target financial reconciliations designed
- [x] Quarantine and deterministic replay workflow designed
- [x] Domain-level mart publish gate designed
- [x] Data-quality audit tables specified
- [x] Fault-injection and gate test scenarios created
- [x] Machine-readable data-quality contract created
- [x] Day 4 completion report created
- [x] Nineteen source data contracts and twenty field-level logical mappings created
- [x] Ten KPI paths cross-referenced to source fields or DQ audit source
- [x] Eighteen synthetic scenarios specified without claiming generated data
- [x] Week 1 architecture risks and decision record reviewed
- [x] Bilingual project pitch drafted, including English interview script
- [x] Contract validation script and three tests passing

## Day 1 gate

- [x] Python package, environment configuration and CLI implemented
- [x] Two PostgreSQL raw/audit migrations and exact-date/knowledge-cutoff lookup authored
- [x] Versioned, atomic snapshot loader and raw mutation triggers authored
- [x] Docker Compose development and isolated test services authored
- [x] Two small synthetic source-history fixtures added
- [x] Geliştirme ve test servisleri sağlıklı. Test bağlantısının küme kimliği `postgres-test` konteyneriyle, veritabanı ve rolü `banking_dw_test` ve `banking_test` ile eşleşti.
- [x] Gün 2 uygulamasından önce mevcut 30 test 76,148 saniyede geçti. Başarısız veya atlanan test yok.

### Doğrulama kayıtları

- **İlk proje kaydı.** 17 test geçti, 13 PostgreSQL entegrasyon testi atlandı.
- **Erol’un daha sonraki yerel doğrulaması.** Geliştirme (55433) ve test (55432) konteynerleri `healthy` durumundaydı. `check-db` PostgreSQL 16.13 bildirdi. `migrate`, `001_raw_audit.sql` ve `002_as_of_snapshot.sql` dosyalarını uyguladı. `scripts/run_tests.py --integration` 76.179 saniyede 30 test çalıştırdı. Sonuç 30 başarılı, 0 başarısız, 0 atlanan.
- **21 Kasım 2026 oturumu.** Kod incelemesinde çalıştırıcının `banking_dw_test` veritabanını ve `banking_test` rolünü kullandığı, entegrasyon testlerinin migration öncesinde `current_database()` sonucunda `_test` son ekini aradığı ve Compose servislerinin ayrı volume kullandığı görüldü. Docker istemci yapılandırmasına erişim reddedildi ve API bağlantısı kurulamadı. Servis sağlığı ve canlı veritabanı kimliği doğrulanamadı. Test çalıştırıcısı başlatılmadı (0 test çalıştı).

## Gün 2 kapanış kanıtı

| Kontrol | Başarılı | Başarısız | Atlanan |
|---|---:|---:|---:|
| Küçük veride Gün 2 testleri | 18 | 0 | 0 |
| Varsayılan test paketi | 35 | 0 | 13 |
| Ayrılmış PostgreSQL dahil tam paket (77,775 saniye) | 48 | 0 | 0 |

- Seed 104729, 181 gün, 1.000 benzersiz müşteri ve 1.500 benzersiz hesap. `data/generated/day02-a` ve `day02-b` klasörlerinin her birinde 729 JSONL, 343.517 satır ve 43.578.947 veri byte'ı doğrulandı.
- Bağımsız doğrulayıcı her iki üretimde alanları, referansları, tarihleri, dönem kapsamını, geçmişin korunmasını ve dosya envanterini kontrol etti. Doğrudan byte karşılaştırmasında manifest dahil 730 dosyanın tamamı eşleşti. Manifest SHA-256 özeti `e84843fe3b1c29398f91a5f5242e3578fa50fa34ec2431aa85ca6b1ee564aa82`.
- Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo arasındaki referansları doğruladı. Gün 2 yalnızca dokuz kaynağı üretir. Kaynak geçmişlerinin ambar SCD tablolarına dönüşümü ve KPI ölçümü açıktır.

## Gün 3 kapanış kanıtı

Gün 2 girdisi 729 dosya ve 343.517 satırla yeniden doğrulandı. Seed 104729 ve aynı 181 günlük takvimle `data/generated/day03-a` ile `day03-b` üretildi. Her koşuda 1.088 JSONL dosyası, 24.856 satır ve 7.117.798 JSONL byte'ı bulundu. Manifest dahil 1.089 dosya doğrudan karşılaştırıldığında eşleşti. Manifest SHA-256 özeti `30544210f1ceb4734e654a9458b9120d1dad2eda86617cd7b788f0af151e51bb`.

- Dönem sonunda 400 farklı kredinin 391'i aktif, 4'ü kapanmış, 5'i terkin edilmişti. Günlük kredi görüntülerinde toplam 10.428 satır vardı. 1.725 taksit ve 409 durum olayı doğrulandı.
- 138 ödeme, 150 dağıtım satırıyla özgün para biriminde tam eşleşti. 12 ödeme birden fazla taksite dağıtıldı. Kalan anapara TRY, USD ve EUR için ayrı ayrı doğrulandı.
- 12.000 işlemin 10.590'ı başarılı, 875'i başarısız, 535'i ters işlemdi. Başlangıç katalogları 3 ürün ve 3 işlem türü içerdi.

| Kontrol | Başarılı | Başarısız | Atlanan |
|---|---:|---:|---:|
| Gün 3 testleri | 14 | 0 | 0 |
| Varsayılan paket | 49 | 0 | 13 |
| Doğrulanmış postgres-test kümesinde tam paket (81,204 saniye) | 62 | 0 | 0 |

Gün 3 teslimi kaynak üretimi ve doğrulamasıyla sınırlıydı.

## Gün 4 doğrulama kayıtları

| Koşu | Başarılı | Başarısız | Atlanan |
|---|---:|---:|---:|
| Varsayılan paket | 56 | 0 | 18 |
| `--integration`, doğrulanmış `banking_dw_test` / `banking_test` (119,941 saniye) | 74 | 0 | 0 |

- 19 kaynak sözleşmesindeki alanlar ve null kuralları, canlı PostgreSQL staging kolonlarının tipleri, sayısal hassasiyetleri ve ölçekleriyle karşılaştırıldı.
- 1 Şubat 2025 günlük verileri ve 1 Ocak başlangıç kataloglarından 15 sentetik raw snapshot işlendi. **438 raw = 438 kabul + 0 karantina.** CLI ile aynı snapshot tekrar çağrıldığında `REPLAYED` döndü.
- Hata enjeksiyonunda iki yinelenen bakiye satırı `ACC-004`, iki ondalığı aşan tutar `CON-002` ile karantinaya alındı. **4 raw = 1 kabul + 3 karantina.** Yeni kaynak revizyonu kabul edildi ve eski revizyonun hata kayıtları korundu.
- Bir satır eksikken diğer satırın iki hedefe birden yazılması test edildi. Toplamlar eşit görünmesine rağmen `REC-001` işlemi geri aldı. Sağlıklı tekrar çağrısı başarılı oldu.
- `stage` tek snapshot içindeki kuralları uygular. Gün 4 kapanışında çok kaynaklı staging kontrolleri, karantina çözüm iş akışı, mart yayın kararları ve tüm dönem raw/staging provası açıktı.

## Gün 5 tam dönem provası

Amaç, altı aylık sentetik banka verisini aynı ayarlarla yeniden üretebilmek ve her dosyanın tipli staging'e kadar izini sürebilmektir. Kabul ölçütleri her dosyanın manifest ve veritabanı kaydıyla eşleşmesi, her sağlıklı raw satırının bir kez kabul edilmesi ve tekrar koşusunda sıfır yeni satır yazılmasıdır.

| 1 Ocak–30 Haziran 2025, seed 104729 | Kaynak görüntüsü | Doğrulanan raw | Staging kabulü | Karantina | Yeni raw satırı | Süre |
|---|---:|---:|---:|---:|---:|---:|
| İlk yükleme | 1.815 | 368.369 | 368.369 | 0 | 368.369 | 112,313 sn |
| Tekrar | 1.815 | 368.369 | 368.369 | 0 | 0 | 46,978 sn |

- 181 günde 15 kaynak işlendi. Gün 2 ve Gün 3 toplam 1.817 JSONL üretir. İlk güne ait ürün ve işlem türü kataloglarının Gün 3 sürümleri seçilince 1.815 dosya ve 50.696.296 byte yüklenir. Olay veya kayıt içermeyen 441 dosyanın da kendi görüntüsü ve denetim kaydı vardır.
- İki klasörde manifestler dahil 1.819 girdi dosyası byte düzeyinde eşleşti. İki koşunun dosya başına raw görüntü kimlikleri aynı, yükleme girişimi kimlikleri ayrıydı. Her koşuda 1.815 girişim veritabanındaki raw ve staging denetim kayıtlarıyla eşleşti.
- Ayrı bir salt okunur sorguda PostgreSQL'de saklanan ham içeriklerden SHA-256 ve byte sayısı hesaplandı. Bunlar ve saklanan satır sayıları 1.815 dosyanın manifest kayıtlarıyla eşleşti.
- Yeniden çalıştırmak için proje kökünde `python -m banking_dw.cli rehearse-week02 --output data/generated/<yeni-klasör>` komutunu kullan. Bu oturumun yerel çıktıları `week02-a` ve `week02-b` altında. Her klasörde `attempts.jsonl` dosya ve girişim kimliklerini, `report.json` kaynak bazında sonuçları içerir. Her iki koşuda da test veritabanındaki migration'lar günceldi.

| Gün 5 test koşusu | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Varsayılan çevrimdışı paket | 59 | 0 | 19 | 8,751 sn |
| `--integration`, doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` | 78 | 0 | 0 | 178,238 sn |

Çevrimdışı paketteki 19 atlama, PostgreSQL gerektiren 13 raw/migration, 5 staging/karantina ve 1 kesinti sonrası toparlanma testine aittir. Tam pakette bu testlerin tamamı çalıştı. Sözleşme doğrulayıcısı ayrıca 19 kaynak sözleşmesi, 20 eşleme, 10 KPI yolu ve 18 senaryo arasındaki referansları kontrol etti.

## Hafta 3 — Ortak para birimi boyutu

İş amacı, mevduat, kredi ve işlem tutarlarında aynı ISO para biriminin aynı ambar anahtarına bağlanmasıdır. Kabul ölçütleri her kod için tek üye, tekrar yüklemede sabit anahtarlar ve hatalı bir katalogda tüm yüklemenin geri alınmasıdır.

Hafta 2 provasındaki 1 Ocak 2025 tarihli `src_currency` görüntüsü test ambarında iki kez işlendi. İlk çağrıda **3 eşleşme ve 3 ekleme**, tekrarda **3 eşleşme ve 0 ekleme** görüldü. Salt okunur karşılaştırmada beş boyut satırının tüm alanları ve ilk denetim kaydı iki çağrı arasında birebir eşleşti.

| Sentetik katalog | ISO sayısal kodu | Bu test kümesindeki anahtar | Ondalık basamak | Raporlama para birimi |
|---|---:|---:|---:|---|
| EUR | 978 | 8 | 2 | Hayır |
| TRY | 949 | 9 | 2 | Evet |
| USD | 840 | 10 | 2 | Hayır |

Diğer iki satır ayrılmış üyelerdir (`0 = UNKNOWN`, `-1 = NOT_APPLICABLE`). Pozitif anahtarlar para biriminin ilk yüklemesinde atanır. Kaynak, kodu ve ISO sayısal kodunu taşır. Ad ve ondalık basamak proje metadata'sından gelir. Her başarılı katalog revizyonunun kaydı `audit.currency_dimension_load` içinde tutulur. İlk ekleyen revizyon üyenin `load_batch_id` alanından izlenir.

| Bu teslimin test koşusu | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı paket | 61 | 0 | 23 | 5,252 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 84 | 0 | 0 | 208,909 sn |

23 test canlı PostgreSQL gerektirir. Hafta 2'deki 19 teste eklenen dört entegrasyon testi tekrar ve ilk yükleme izini, geçersiz veya karantinalı girdide geri almayı, Type 0 değişikliği girişimini ve eşzamanlı yüklemeyi kapsar. Sözleşme denetimi de 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Kur dönüşümü, diğer boyutlar, fact tabloları ve KPI hesaplamaları açık.

## Hafta 3 — Ortak tarih boyutu (önceki teslim)

Amaç, sentetik banka verilerinin dönem sonu ve haftalık raporlarında aynı tarihi aynı anahtarla kullanmaktır. Kabul ölçütleri her raporlama gününün tek anahtarla eşleşmesi, ay sonu ve önceki açık seansın doğru belirlenmesi, tekrar koşusunda kayıtların korunmasıdır.

- Test kümesinde `005_date_dimension.sql` uygulandı. 365 takvim günü, önceki seansı belirlemek için 31 Aralık 2024 ve iki özel üye ile toplam 368 satır oluştu. İkinci migration çağrısı boş liste döndürdü. Tüm satırların teknik alanları dahil karşılaştırması eşleşti.
- Geliştirme sırasında ilk test migration'ı, özel üyelerin NULL tarih değerlerinin SQL tipi nedeniyle geri alındı. Tip belirtildikten sonraki ilk uygulama ve tekrar koşusu yukarıdaki sonucu verdi.
- O teslimde tarih eşleştirmesi doğrulandı. Güncel seans değerleri aşağıdaki sentetik takvim geçişinde ölçüldü.

| Bu oturumun test koşusu | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı paket | 61 | 0 | 26 | 7,112 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 87 | 0 | 0 | 214,496 sn |

Çevrimdışı atlanan 26 test PostgreSQL gerektirir. Yeni üç test takvim alanlarını, seans sınırlarını, ayrılmış üyeleri, değişmezliği ve tekrar çalıştırmayı doğruladı. Sözleşme kontrolünde 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti.

## Hafta 3 — İşlem tarihindeki kanal sınıfı

Amaç, kanalın dijital sınıfı değişse bile her işlemi kendi günündeki sürüme bağlamaktır. Kabul ölçütleri her sentetik işlemin tek eşleşmesi, dönem sınırının doğru uygulanması ve tekrar yüklemede anahtarların korunmasıdır.

- Hafta 2 kataloğu `load-channel --test-db` ile yüklendi. İlk koşuda beş eşleşme ve beş ekleme, tekrarda beş eşleşme ve sıfır ekleme veya kapatma görüldü. Salt okunur sorguda iki koşunun bütün boyut alanları eşleşti.
- 12.000 sentetik işlemin 4.828'i dijital, 7.172'si diğer kanallara bağlandı. Eksik veya birden fazla eşleşme sıfırdı. Sayımlar bütün işlem durumlarını kapsar. KPI uygunluk filtreleri ve mart hesabı açıktır.
- Baz katalogda beş açık sürüm vardı. Ayrı entegrasyon örneğinde MOBILE sınıfı 1 Şubat'ta değişti. 31 Ocak eski anahtara, 1 Şubat yeni anahtara bağlandı. Eski kataloğun tekrarı güncel geçmişi korudu.
- Yükleyici bir eski sürümün sınıfını geriye dönük değiştiren veya bilinen bir dönemi atlayan dosyayı reddeder. Böyle düzeltmeler için denetimli yeniden yükleme süreci açıktır.

| Bu oturumun test koşusu | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı paket | 61 | 0 | 30 | 11,418 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 91 | 0 | 0 | 250,344 sn |

Çevrimdışı atlanan 30 test canlı PostgreSQL gerektirir. Dört yeni test dönem sınırını, tekrar yüklemeyi, eşzamanlılığı ve hatada geri almayı kapsar. Ayrı kontrolde doğrudan SQL ile eklenmek istenen çakışan dönemi de PostgreSQL reddetti. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

## Hafta 3 — İşlem gününde geçerli tür ve uygunluk

Amaç, bir türün uygunluk kuralı değiştiğinde eski işlemlerin o günkü sınıfını korumaktır. Kabul ölçütleri tek tarihsel eşleşme, değişim sınırında doğru sürüm ve tekrar yüklemede sabit anahtardır.

Hafta 2 provasının seçtiği Gün 3 kataloğunda üç sentetik tür vardı. İlk yüklemede üç sürüm açıldı. Tekrarda üçü de eşleşti, sıfır sürüm açıldı veya kapandı. Tüm boyut alanları iki sorguda eşleşti. Aşağıdaki sonuçlar altı aylık JSONL girdilerinden bağımsız olarak sayılıp PostgreSQL eşleştirmesiyle karşılaştırıldı.

| Sentetik tür | Finansal | Tür düzeyinde uygun | Olay sayısı |
|---|---|---|---:|
| SYN-TRANSFER | Evet | Evet | 11.077 |
| SYN-FEE | Evet | Hayır | 923 |
| SYN-INQUIRY | Hayır | Hayır | 0 |

12.000 olayın tamamı işlem gününde tek sürüme bağlandı. Bu sayılara başarısız ve ters işlemler de dahildir. Müşterinin işlemi başlatması, işlem durumu ve ters işlem bağlantısı olay düzeyinde tutulur. Aktif müşteri KPI hesabı ve geçmiş sınıfları geriye dönük düzeltme süreci açıktır.

Değişim testi, İstanbul'da 1 Şubat 2025 gece yarısından bir saniye önceki işlemi eski uygunluk kuralına, tam gece yarısındaki işlemi yeni kurala bağladı. İki kataloğun tekrarı iki teknik anahtarı korudu. Kanal ve işlem türü aynı tarihsel yükleme kodunu kullanıyor. Önceki teslimin beş kanallık kataloğu da mevcut CLI üzerinden tekrar çağrıldı ve sıfır ekleme ile sıfır kapatma döndürdü.

| Bu oturumun test koşusu | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı paket | 61 | 0 | 33 | 6,575 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 94 | 0 | 0 | 268,191 sn |

Çevrimdışı atlanan 33 test PostgreSQL gerektirir. Sözleşme kontrolü ayrıca 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

## Sentetik eğitim takvimine geçiş

Önceki takvimin kullanım hakları için yazılı izin doğrulanamadığından seansları proje içi kuralla ürettik. 008 numaralı migration yeni kurulumda doğrudan sentetik veriyi oluşturur. Önceki test veritabanında 005'in kayıtlı checksum'ı ve uygulanma zamanı korundu. Güncelleme 368 anahtarın tarihlerini ve ilk yükleme zamanlarını koruyarak tamamlandı. Tekrarda sıfır migration uygulandı.

Boş bir PostgreSQL 16 test kümesine tüm migration dizisi uygulandı. 366 tarihli satır ve iki ayrılmış üyenin içerikleri, kaynak etiketleri, migration kimlikleri ve satır özetleri yükseltilmiş veritabanıyla eşleşti. İki kurulumun yükleme ve güncelleme zamanları karşılaştırma dışında tutuldu. Hafta 2'nin 1.815 görüntüsü yine 181 ayrı tarihe eksiksiz bağlandı. Bu altı aylık dönemde 117 tam, 6 yarım ve 58 kapalı sentetik gün var.

Eski takvim yerel Git geçmişinde bulunur. Gelecekte herkese açık bir teslim için incelenen güncel dosyalar geçmiş taşımayan yeni bir depoya aktarılmalıdır.

| Bu oturumun test koşusu | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı paket | 61 | 0 | 33 | 7,970 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` | 94 | 0 | 0 | 274,854 sn |

Çevrimdışı atlanan 33 test PostgreSQL gerektirir. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

## Hafta 3 — Günlük hesap ve kredi görüntülerinde geçerli ürün

Amaç, bir hesabı veya krediyi geçmiş bir gün için raporlarken o tarihte geçerli ürün grubunu kullanmaktır. Hafta 2 provasından seçilen tam sentetik katalog ayrılmış test kümesine yüklendi. Üç ürün sürümü eklendi. Aynı yüklemenin tekrarında üç sürüm eşleşti, sıfır sürüm açıldı veya kapandı. Tüm alanları içeren satır özetleri tekrar öncesi ve sonrasında eşleşti.

181 güne ait hesap ve kredi JSONL dosyalarında ürün bazında satırları ve ayrı kimlikleri saydık. Sonuçları aynı kaynağın ilk revizyonundaki günlük görüntülerin SQL eşleşmesiyle karşılaştırdık.

| Sentetik ürün | Günlük satır | Ayrı hesap veya kredi | Eşleşmeyen | Çoklu eşleşme | Yanlış ürün ailesi |
|---|---:|---:|---:|---:|---:|
| SYN-DEMAND | 33.064 | 725 | 0 | 0 | 0 |
| SYN-TERM | 35.687 | 775 | 0 | 0 | 0 |
| SYN-PERSONAL | 10.428 | 400 | 0 | 0 | 0 |

Ürün kataloğu ürün adını, grubunu ve kategorisini içermediğinden bu üç alan proje metadatasındaki sentetik etiketlerden gelir. Kaynak ürün durumunu da bildirmediği için bu alan NULL tutulur. Yayımlanmış hiyerarşinin geçmişe dönük düzeltme süreci ile hesap ve kredi fact tabloları açıktır.

Şubat başındaki grup ve kategori değişikliği testinde önceki sürüm 1 Şubat'ta kapandı ve aynı gün yeni anahtar geçerli oldu. Mart kataloğundaki ad düzeltmesi her iki sürümün anahtarını ve ilk yükleme kaydını korudu. Daha önce yayımlanmış Ocak dönemine yeni bir sınıf ekleme girişimi reddedildi. İşlem sonunda boyut satırları korundu ve reddedilen yükleme için başarı kaydı oluşmadı.

| Ürün boyutuyla birlikte çalıştırılan paket | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı | 63 | 0 | 35 | 5,869 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 98 | 0 | 0 | 281,606 sn |

Çevrimdışı koşuda atlanan 35 test PostgreSQL bağlantısı gerektirir. Tam pakette bu testlerin tümü çalıştı. Ayrıca 19 kaynak sözleşmesi, 20 eşleme, 10 KPI yolu ve 18 senaryo için sözleşme denetimi geçti.

## Hafta 3 — Görüntü tarihinde servis şubesi ve bölge

Amaç, hesabın servis şubesi veya şubenin bölgesi değiştiğinde geçmiş günleri o gün geçerli organizasyonla raporlayabilmektir. Test kümesinde üç sentetik şube yüklendi. Aynı katalog ikinci kez çağrıldığında eklenen ve kapanan sürüm sayıları sıfırdı. Anahtarlar, alanlar ve teknik zaman damgaları dahil üç satırın içeriği korundu.

181 günlük JSONL kaynaklarından hesap, atama, şube ve kredi kayıtlarını okuyarak hesaplanan sayılar SQL sonucuyla şube ve bölge bazında eşleşti. 1.500 hesabın 365'i dönem içinde servis şubesi değiştirdi. Kredi görüntüleri 400 ayrı krediye aitti.

| Sentetik şube | Bölge | Açık hesap görüntüsü | Kredi görüntüsü |
|---|---|---:|---:|
| SYN-B01 | SYN-R1 | 20.921 | 3.627 |
| SYN-B02 | SYN-R2 | 20.639 | 3.155 |
| SYN-B03 | SYN-R1 | 22.254 | 3.646 |
| Toplam | | 63.814 | 10.428 |

4.937 kapalı hesap görüntüsünde geçerli atama sayısı sıfırdı. 79.179 satırın her birinde kaynak dosyalarından beklenen şube ve bölgeyi hesap veya kredi kimliği ve tarihe göre SQL sonucuyla karşılaştırdık. Tümü eşleşti.

Bölge değişikliği ayrı bir entegrasyon testinde sınandı. Değişim gününde yeni anahtar kullanıldı ve şube adının düzeltilmesi iki tarihsel anahtarı da korudu. Sentetik şube kataloğunda şehir ve şube yaşam döngüsü alanları bulunmuyor. Hesap ve kredi fact yüklemeleri açık.

| Şube boyutuyla birlikte çalıştırılan paket | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı | 64 | 0 | 38 | 6,328 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 102 | 0 | 0 | 302,527 sn |

Çevrimdışı koşuda atlanan 38 test PostgreSQL bağlantısı gerektiriyor. Tam koşuda hepsi geçti. Sözleşme denetiminde 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo doğrulandı.

## Hafta 3 — Görüntü tarihinde müşteri ve segment

Amaç, hesap ve kredi görüntülerini müşterinin o günkü nitelikleriyle raporlamaktır. Ayrılmış test kümesine 181 ardışık günün müşteri ve segment dosyaları çiftler halinde yüklendi. 1.000 müşterinin 199'u segment değiştirdi. Toplam 1.199 sürüm açıldı, 199 sürüm kapandı. Aynı 181 çiftin tekrarında ekleme ve kapatma sayıları sıfırdı. Anahtarlar ve teknik tarihler dahil boyut satırlarının özeti aynı kaldı.

Her gün için edinim tarihi, müşteri tipi, durum, şehir ve segmenti sentetik JSONL dosyalarından bağımsız olarak çıkardık. 93.738 müşteri gözleminin tamamı o gün geçerli ambar sürümüyle eşleşti.

| Sentetik kaynak | Günlük satır | Eksik müşteri sürümü | Çoklu eşleşme |
|---|---:|---:|---:|
| Müşteri | 93.738 | 0 | 0 |
| Hesap | 68.751 | 0 | 0 |
| Kredi | 10.428 | 0 | 0 |

Doğum yılı grubu ve ikamet bölgesi kaynakta bulunmadığı için NULL tutulur. Daha önce yayımlanmış bir güne düzeltme uygulama süreci ile hesap ve kredi fact yüklemeleri açıktır.

Entegrasyon testinde şehir ve durum değişikliği, ardından yalnızca segment değişikliği ayrı günlerde uygulandı. Her iki değişim gününde yeni sürüm açıldı. Eksik gün, uyumsuz dosya çifti, karantinalı kayıt ve geçmiş segmentin yeniden yazılması yüklemeyi durdurdu.

| Müşteri boyutuyla birlikte çalıştırılan paket | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı | 66 | 0 | 41 | 7,630 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 107 | 0 | 0 | 328,212 sn |

Çevrimdışı koşuda atlanan 41 test PostgreSQL gerektirir. Tam pakette hepsi geçti. Ayrı sözleşme denetimi 19 kaynağı, 20 eşlemeyi, 10 KPI yolunu ve 18 senaryoyu doğruladı.

## Hafta 3 — Hesap geçmişi ve işlem gününde hesap eşleşmesi

Amaç, hesap ve işlem raporlarını o tarihteki hesap sahibi, ürün, durum ve servis şubesiyle hazırlamaktır. 181 günlük sentetik prova 1.500 ayrı hesap için 2.074 sürüm üretti. 365 hesap şube değiştirdi, 209 hesap kapandı. İkinci koşuda 181 çiftin tamamı tekrar olarak tanındı. Anahtarlar ve teknik zaman damgaları dahil bütün sürümler aynı kaldı.

| Sentetik kaynak | Satır | Eşleşmeyen | Çoklu eşleşme |
|---|---:|---:|---:|
| Günlük hesap | 68.751 | 0 | 0 |
| İşlem | 12.000 | 0 | 0 |

Her hesap ve gün için kaynaktaki sahip, açılış/kapanış tarihi, para birimi, ürün, durum, geçerli şube ve teknik hesap işareti boyutla karşılaştırıldı. 63.814 açık ve 4.937 kapalı hesap görüntüsünün tamamı eşleşti. Her işlem İstanbul tarihindeki açık hesaba bağlandı. Para birimi ve kaynakta dolu olan işlem müşteri kimlikleri hesapla eşleşti. Günlük hesaplarda müşteri, mevduat ürünü, para birimi ve açık hesapların servis şubesi referanslarında eksik eşleşme görülmedi.

Hesap ve müşteri yükleyicileri günlük dosya çifti ve geçmiş aralığı kontrollerini paylaşır. Müşteri boyutunun daha önce kaydedilmiş 181 segment geçmişi özeti kaynaklardan yeniden hesaplandı ve tamamı eşleşti. Kredi boyutu, bakiye ve işlem fact yüklemeleri açık.

Teknik hesap işareti altı aylık kaynakta değişmedi. Ayrı entegrasyon testinde kapanış sonrasında yapılan işaret düzeltmesi üç tarihsel sürümün anahtarlarını ve ilk yükleme kayıtlarını korudu. Başka bir testte servis şubesi sabitken ürün ve hesap sahibinin ayrı günlerde değişmesi iki yeni sürüm oluşturdu.

| Hesap boyutuyla birlikte çalıştırılan paket | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı | 67 | 0 | 44 | 7,235 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 111 | 0 | 0 | 352,043 sn |

Çevrimdışı koşuda atlanan 44 test PostgreSQL gerektirir. Tam pakette hepsi geçti. Sözleşme denetimi ayrıca 19 kaynağı, 20 eşlemeyi, 10 KPI yolunu ve 18 senaryoyu doğruladı.

## Hafta 3 — Gün sonunda geçerli kredi sözleşmesi

181 günlük sentetik provada 400 kredi için 400 sözleşme sürümü açıldı. 10.428 günlük kredi gözleminin sahibi, para birimi, kullandırım tarihi ve anaparası, ilk vadesi, ürünü, şubesi, güncel vadesi ve yeniden yapılandırma alanları kaynak dosyalarıyla eşleşti. İlk ay vadeleri, kullandırımda yayımlanan aylık ödeme planlarıyla ayrıca doğrulandı. 139 kredi üç ay, 129 kredi dört ay ve 132 kredi altı ay vadeliydi.

| Sentetik kaynak | Gözlem | Eşleşmeyen | Çoklu eşleşme |
|---|---:|---:|---:|
| Günlük kredi | 10.428 | 0 | 0 |
| Taksit planı satırı | 1.725 | 0 | 0 |
| Ödeme | 138 | 0 | 0 |
| Ödeme dağılımı | 150 | 0 | 0 |
| Kredi durum olayı | 409 | 0 | 0 |

Olayların 400'ü kullandırım, 4'ü kapanış, 5'i kayıttan düşmeydi. Bu veri setinde yeniden yapılandırma yoktu. 181 günlük çiftin tekrarında sıfır sürüm açıldı veya kapandı. Anahtarlar ve teknik zaman damgaları dahil tüm boyut satırları aynı kaldı. Kaynak faiz oranı sağlamıyor. Dönem sonu kredi bakiyesi, gecikme hesapları, günlük hesap bakiyesi ve kur hattı açık.

Günlük kredi satırlarının müşteri, kredi ürünü, servis şubesi ve para birimi bağlantıları ayrıca kontrol edildi. Dört hedefte de eksik eşleşme sayısı sıfırdı. Ayrı entegrasyon örneğinde İstanbul gece yarısına denk gelen yeniden yapılandırma doğru güne yazıldı. Aynı gün iki olay tek sürümde sayıldı. Ertesi gün diğer koşullar sabitken üçüncü olay yeni sürüm açtı. İlk üç aylık vade korundu. Bu senaryo için tekrar koşusu dahil krediye özel dört test 16,723 saniyede geçti.

| Kredi boyutuyla birlikte çalıştırılan paket | Başarılı | Başarısız | Atlanan | Süre |
|---|---:|---:|---:|---:|
| Çevrimdışı | 69 | 0 | 46 | 7,004 sn |
| Doğrulanmış `postgres-test` / `banking_dw_test` / `banking_test` üzerinde tam paket | 115 | 0 | 0 | 367,095 sn |

Çevrimdışı koşuda atlanan 46 test PostgreSQL gerektirir. Tam pakette hepsi geçti. Sözleşme denetimi ayrıca 19 kaynağı, 20 eşlemeyi, 10 KPI yolunu ve 18 senaryoyu doğruladı.

## Hafta 3 — Kalite kuralı sürümleri

Amaç, kalite sonucunun hangi kural, eşik ve yayın politikasıyla üretildiğini izleyebilmektir. Kabul ölçütleri 66 katalog kuralının yüklenmesi, tekrarda sıfır ekleme, sürüm artırıldığında geçmişin korunması ve aynı sürüme çelişkili tanım geldiğinde bütün yüklemenin geri alınmasıdır.

`postgres-test` / `banking_dw_test` / `banking_test` üzerinde `load-dq-rules --test-db` ilk koşuda 66 kural eşleştirdi ve 66 satır ekledi. İkinci koşuda aynı 66 kural eşleşti ve sıfır satır eklendi. High seviyesindeki kuralların yayın kararı ilgili eşik değerlendirmesine bağlıdır. Kalite sonuçlarının fact tablosuna yazılması açıktır.

Çevrimdışı pakette 71 test geçti, PostgreSQL gerektiren 47 test atlandı. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Ayrılmış test hedefinde tam pakette 118 test 368,193 saniyede geçti. Atlanan veya başarısız test sayısı sıfırdı. İki kuralın ortak eşiği değiştirildiğinde sürümü artırılmayan kural tüm yüklemeyi geri aldırdı. İki sürüm de artırıldığında yalnızca iki yeni satır eklendi ve önceki satırlar anahtarları, eşikleri ve yükleme zamanlarıyla korundu. Bu aşamanın kabul ölçütleri karşılandı.

## WF-1 — Doğrulama ve replay provası

`scripts/verify_dw_gate.py` test hedefini doğrular. Tam prova modunda beş referans kataloğunu, aynı tarihli snapshot çiftleriyle müşteri, hesap ve kredi boyutlarını, ayrıca kalite kuralı kataloğunu yükler. Tarih boyutunu migrasyon kurar. Yedi as-of sorgusu tarihsel eşleşmeleri denetler. Kapalı hesap için beklenen güncel şube ataması sayısı sıfırdır.

### Önceki geliştirme oturumunda çalıştırılan kontroller

`scripts/verify_dw_gate.py --full-rehearsal --max-days 3` ile 1–3 Ocak 2025 için üretilen 35 sentetik snapshot doğrulandı. 23.801 raw satırın tamamı staging'e kabul edildi, karantina sıfırdı. İkinci geçiş aynı 35 snapshot kimliğini kullandı. Raw katmanı ve dokuz boyut yükleyicisinin her biri sıfır satır ekledi. Yedi as-of sorgusunda yetim ve çoklu eşleşme sayısı sıfırdı. Yerel kanıt `data/generated/gate-20261123T234207340149Z/report.json` dosyasındadır.

`--quick` hedefin `postgres-test:55432 / banking_dw_test / banking_test` olduğunu doğruladı. Sözleşme denetiminde 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti. Çevrimdışı pakette 75 test geçti, PostgreSQL gerektiren 47 test atlandı. Entegrasyon açıkken aynı paketteki 122 testin tamamı 373,887 saniyede geçti. Atlanan veya başarısız test sayısı sıfırdı.

Aynı üç günlük komut ikinci bir temiz çıktı dizininde de geçti. Önceden yüklenmiş kaynakla hem ilk geçiş hem replay, raw ve boyutlarda sıfır satır ekledi. İkinci yerel rapor `data/generated/gate-20261123T235029144239Z/report.json` dosyasındadır.

### Kullanıcının çalıştırdığı 181 günlük tam prova

Kullanıcı kendi terminalinde `--full-rehearsal` koşumunu tamamladı. Kapanışta `data/generated/gate-20261123T235357529363Z/report.json`, iki alt rapor ve iki `attempts.jsonl` günlüğü karşılaştırıldı. Rapor durumu `SUCCEEDED`, aşama `complete` idi. Sentetik dönem 1 Ocak–30 Haziran 2025 arasındaki 181 günü kapsadı.

| Ölçüt | İlk geçiş | Replay |
|---|---:|---:|
| Kaynak / snapshot | 15 / 1.815 | 15 / 1.815 |
| Extract boyutu (bayt) | 50.696.296 | 50.696.296 |
| Raw satırı / staging'e kabul | 368.369 / 368.369 | 368.369 / 368.369 |
| Karantinaya alınan satır | 0 | 0 |
| Yeni raw satırı | 0 | 0 |
| Dokuz boyut yükleyicisinin çağrı sayısı | 549 | 549 |
| Yeni boyut satırı | 0 | 0 |

İki günlükte aynı 1.815 dosya aynı snapshot kimliklerine bağlandı. Raw ve staging kayıtlarının tamamı ilk geçişte de `REPLAYED` durumundaydı. Dokuz yükleyicinin her biri iki geçişte de `inserted == 0` bildirdi.

| As-of sorgusu | Sentetik gözlem | Yetim | Çoklu eşleşme |
|---|---:|---:|---:|
| Hesap | 80.751 | 0 | 0 |
| Şube | 79.179 | 0 | 0 |
| Kanal | 12.000 | 0 | 0 |
| Müşteri | 172.917 | 0 | 0 |
| Kredi | 12.850 | 0 | 0 |
| Ürün | 79.179 | 0 | 0 |
| İşlem türü | 12.000 | 0 | 0 |

Hesap tutarsızlığı, şube atama ve sürüm hataları ile yanlış ürün alanı sayaçları da sıfırdı. WF-1 kabul ölçütleri karşılandı.

## Hafta 3 — MAP-018 günlük döviz kuru fact'i

Amaç, sentetik kaynak kur yayınlarını tarih ve para birimi bazında deterministik biçimde raporlanabilir hale getirmektir. Kabul ölçütleri; fact grain'inin tarih/döviz/tür olması, kur değerlerinin `numeric(20,10)` saklanması, TRY için `1` kullanılması, kaynak yayın zamanının korunması ve MID ile açık iş günü kayıtlarının uygunluğunun doğru belirlenmesidir. Günlük hesap bakiyesi fact'i sonraki açık geliştirme dilimidir.

İlk yükleme her uygun kaydı bir kez yazdı. Eşzamanlı replay sıfır yeni satır üretti; eşdeğer revizyon da sıfır yeni satır üretti ve mevcut lineage kayıtlarını korudu. Çelişkili yayın, karantinaya alınmış girdi veya eksik boyut eşleşmesi partinin tamamını geri aldı. Replay denetimi, silinmiş fact satırının yeniden oluşturulmasını da kapsadı. Eşzamanlılık davranışı `READ COMMITTED` altında doğrulandı.

| Doğrulama | Sonuç |
|---|---|
| İnceleme öncesi tam paket, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 129 geçti, 0 başarısız, 0 atlandı; 423,223 sn |
| İnceleme sonrası nihai odaklı koşu, aynı test hedefi | 4 geçti, 0 başarısız, 0 atlandı; 47,714 sn |
| İlk düzeltme koşusu | Regex beklentisi nedeniyle 3 geçti, 1 başarısız; beklenti düzeltildikten sonraki nihai 4/4 odaklı koşu geçti |
| Çevrimdışı paket | 78 geçti, 52 atlandı; önceki çevrimdışı kanıt 78 geçti, 51 atlandı |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |

Güncel tam 130 testlik paket yeniden çalıştırılmadı; 129 testlik tam paket ve inceleme sonrası 4 odaklı test ayrı kanıtlardır. WF-1'in 181 günlük kullanıcı provası geçmiş kanıt olarak kalır ve MAP-018 için yeniden çalıştırılmadı. Bu nedenle kabul edilen doğrulama, yukarıdaki test ve veri davranışı kanıtlarıyla sınırlıdır.

## Hafta 3 — MAP-001–MAP-006 günlük hesap bakiyesi fact'i

Migration 017 ve `load-account-balances`, sentetik kaynak bakiyelerini bir hesap, bakiye tarihi ve para birimi başına tek satırda yayımlar. Hesap, müşteri, ürün ve şube anahtarları bakiye tarihindeki yarı açık SCD2 aralıklarından çözülür. Döviz için aynı günün MID kuru, o gün yoksa en fazla beş takvim günü önceki son uygun iş günü MID kuru seçilir. TRY için kur 1'dir ve kur tarihi olarak bakiye tarihi saklanır. Orijinal defter ve kullanılabilir bakiyeler korunur, iki TRY karşılığı kuruşa yuvarlanır.

Karantina, ham/staging ayrışması, hesap yaşam döngüsü, para birimi, eksik boyut veya kur ve çelişkili fact satırı partiyi atomik olarak reddeder. Tarih ve para birimi bazında orijinal tutar toplamlarının ve satır adetlerinin eşitliği odaklı testte doğrulandı. Geç gelen kur ve eşdeğer kaynak revizyonu ilk kur tarihini veya kaynak satırını değiştirmedi. Opus incelemesi sonrası replay, ilk partiyle ilişkili fact satırı sayısını ve kaynak satır numaralarını da denetler.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu | 0 geçti, 3 hata. Sentetik hesap ekstreleri gün atladığı için testler veri hazırlama sırasında durdu. |
| Test verisi düzeltildikten sonra odaklı koşu | 3 geçti, 0 başarısız, 0 atlandı • 22,826 sn |
| Opus incelemesi sonrası odaklı koşu | 3 geçti, 0 başarısız, 0 atlandı • 23,159 sn |
| Nihai tam paket, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 133 geçti, 0 başarısız, 0 atlandı • 445,048 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova yeniden başlatılmadı.

## Hafta 3 — MAP-008–MAP-011 işlem fact'i

Migration 018 ve `load-transactions` sentetik işlem olaylarını kaynak sistemi ve işlem kimliği başına tek satırda yayımlar. Başarılı, başarısız, iptal ve reversal olayları saklanır. İstanbul işlem tarihi, hesap, müşteri, ürün, şube, kanal ve işlem türünün tarihsel anahtarlarını belirler. Müşteri başlatmadığı ve müşteri kimliği taşımadığı için özel üye gerektiren olaylar bilinmeyen müşteri anahtarını kullanır.

Brüt ve yön işaretli tutarlar kaynak para biriminde ve TRY olarak saklanır. Döviz dönüşümü aynı günün MID kurunu ya da en fazla beş takvim günü önceki son uygun iş günü MID kurunu kullanır. TRY kuru 1'dir. Migration 019, staging'in kabul ettiği sıfır tutarlı olayların da korunmasını sağlar. Uygunluk bayrağı başarılı, müşteri başlatımlı, finansal ve KPI'ya uygun türdeki olayları sayar. Tarihsel kanal anahtarı MAP-011 için gereken dijital sınıflamayı sağlar. Rapor kesim tarihine göre reversal dışlama ve dijital pay toplama aylık mart dilimindedir.

Odaklı sentetik testler kaynak satır sayısı ve işaretli tutar toplamının fact ile eşitliğini, geç gelen kura rağmen replay'de ilk lineage ve değerlemenin korunmasını, aynı ve ayrı partide reversal eşleşmesini ve hatalı partinin atomik reddini doğruladı.

| Doğrulama | Sonuç |
|---|---|
| İlk iki odaklı koşu | Her koşuda 2 hata. Sentetik extract sınırı, test sorgusu ve test revizyon numarası düzeltildi. |
| Nihai odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 2 geçti, 0 başarısız, 0 atlandı • 20,198 sn |
| Çevrimdışı paket | 78 geçti, 0 başarısız, PostgreSQL gerektiren 57 test atlandı |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Opus incelemesi | Antigravity çağrısı inceleme sonucu üretmedi. Yerel kod incelemesi tamamlandı. |
| Tam entegrasyon paketi, doğrulanmış aynı test hedefi | 135 geçti, 0 başarısız, 0 atlandı • 486,405 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — MAP-012–MAP-016 ay sonu kredi fact'i

Migration 020 ve `load-loan-monthly`, sentetik kredi sözleşmesi başına takvim ayı sonunda bir satır yayımlar. Ödenmemiş anapara, kullandırım tutarından anapara tahsilatı ve write-off çıkarılarak bulunur. MVP kapitalizasyonu sıfırdır. DPD, kalan anapara ve faizi toplamı 0,01'i aşan en eski vadesi geçmiş taksitten hesaplanır. 30/90 gün proje bayrakları DPD'den türetilir. Kapanan veya kayıttan düşen kredinin durumu ve sıfır bakiyesi saklanır. Kaynak ayrı tahakkuk verisi sağlamadığı için tahakkuk etmiş faiz NULL'dır.

Takvim ayı sonundaki kredi, müşteri, ürün ve şube sürümleri tarihsel aralıklardan çözülür. TRY kuru 1'dir. Döviz için aynı günün MID kuru, yoksa en çok beş takvim günü önceki uygun iş günü MID kuru kullanılır. İlk yayın girdi snapshot kimliklerini ve kur tarihini saklar. Replay sıfır ekler ve bu girdileri yeniden kullanır. Eksik günlük dosya veya ödeme-dağıtım tutarsızlığı partiyi reddeder.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 1 birim ve 1 entegrasyon testi geçti • 12,563 sn |
| Opus incelemesi sonrası odaklı koşu, aynı hedef | 2 birim ve 1 entegrasyon testi geçti, 0 başarısız, 0 atlandı • 12,644 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Çevrimdışı paket | 80 geçti, 0 başarısız, PostgreSQL gerektiren 58 test atlandı |
| Tam entegrasyon paketi, doğrulanmış aynı hedef | 138 geçti, 0 başarısız, 0 atlandı • 497,535 sn |

Opus incelemesinin ardından yükleyici, kredi boyutunun durum geçişi denetimini tüm olay zincirine yeniden uygular. İncelemede belirtilen aynı kaynak ve günde birden çok boyut yayını olasılığı, `audit.loan_dimension_load` üzerindeki mevcut benzersizlik kısıtıyla engellenir.

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — MAP-017 ve MAP-020 kredi ödeme dağıtımı fact'i

Migration 021–022 ve `load-loan-payment-allocations`, sentetik kaynak sisteminde ödeme kimliği ve dağıtım sıra numarası başına bir satır yayımlar. Anapara, faiz ve ücret ayrı saklanır. Ödeme toplamı, kaynak para biriminde 0,01 toleransla bu bileşenlerin toplamına mutabık olmalıdır. Ay sonu kredi yükleyicisi de aynı REC-005 toleransını kullanır.

Ödeme tarihindeki tarihsel kredi, müşteri, ürün, şube ve kanal anahtarları çözülür. Hesap anahtarı, verilmişse aynı gün, müşteri, para birimi ve tutarla eşleşen başarılı kaynak işlemden gelir. Her dağıtım ödeme, dağıtım ve ilk taksit satırlarına bağlanır. İlk kur tarihi replay'de korunur. Aynı kaynak ve gün için farklı snapshot çifti düzeltme incelemesi gerektirir.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 2 birim ve 2 entegrasyon testi geçti, 0 başarısız, 0 atlandı • 20,352 sn |
| Opus sonrası odaklı koşu, aynı test hedefi | 2 birim ve 2 entegrasyon testi geçti, 0 başarısız, 0 atlandı • 20,535 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Çevrimdışı paket | 80 geçti, 0 başarısız, PostgreSQL gerektiren 59 test atlandı |
| Tam entegrasyon paketi, doğrulanmış aynı test hedefi | 139 geçti, 0 başarısız, 0 atlandı • 505,877 sn |

Opus incelemesi sonrası bir kaynak işleme birden fazla ödeme bağlanması engellendi. Yayımlanmış ve yeni dağıtımların birleşik anapara ve faiz tutarı taksit planını aşarsa yeni parti reddedilir. Taksit planı sentetik kaynak sözleşmesine göre kullandırım günü extract'ından alınır.

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — MAP-019 dış gösterge gözlemi fact'i

Migration 023 ve `load-external-indicators`, makro ve sektör snapshot'larının gözlem revizyonlarını kaynak sistemi ve veri seti bazında ayrı yayımlar. Kaynak değeri, birimi, etiketi, yayın anı ve ilk ham satır bağlantısı korunur. Gösterge tanımı gözlem tarihindeki yarı açık dönemden çözülür ve kaynak birimiyle eşleşir. Yayın günü İstanbul saatine göre belirlenir. `dw.v_external_indicator_observation` güncel en yüksek revizyonu gösterir. Geçmiş rapor kesimlerinde seçim, yayın anı filtresinden sonra yapılır.

Sentetik testte geç gelen eski revizyon kaydedildi, son revizyon bayrağı aynı kaldı ve aynı anahtarın iki kaynak türündeki değerleri ayrı tutuldu. Replay ve eşdeğer snapshot sıfır satır ekledi. Çelişkili aynı revizyon, hatalı birim ve karantina partiyi reddetti.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 3 birim ve 2 entegrasyon testi geçti, 0 atlandı • 11,486 sn |
| Opus sonrası gösterge ve staging koşusu, aynı hedef | 10 birim ve 2 entegrasyon testi geçti, 0 atlandı • 11,867 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, doğrulanmış aynı hedef | 140 geçti, 0 başarısız, 0 atlandı • 512,225 sn |

Opus incelemesinden sonra ham karşılaştırma sözleşme alanlarıyla sınırlandı ve yinelenen gözlem anahtarları staging'de `REF-009` ile sınıflandırıldı. Katalogda farklı birimler için farklı kaynak ad alanlı kodlar ve farklı oturum saat diliminde replay doğrulandı.

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı ve resmî seri indirilmedi.

## Hafta 3 — Veri kalitesi sonucu fact'i

Migration 024–025 ve `load-data-quality-results`, değerlendiricinin ürettiği sonuçları kural kodu, veri seti ve tamamlanmış özgün pipeline run başına bir satır olarak yayımlar. Tam kural sürümü ve önem ağırlığı saklanır. Mantıksal kalite çalışma tarihi tarih boyutuna bağlanır ve run için sabit kalır. Sıfır kontrol edilen satır `NOT_EVALUATED` ve NULL oran üretir. Critical hatalar bloklanır, High hatalar kural eşiğine göre sınıflanır ve Medium hatalar uyarı üretir. Kontrol sayıları ve sayılardan hesaplanamayan eşik kararları değerlendiriciden gelir.

Opus incelemesi sonrası veri setine özel kural hedefi, yayımlama anındaki karantina sayısı ve kaynak çıkarımına göre çalışma tarihi yükleyicide doğrulanır. Critical ve Medium bloklama politikası veritabanında da korunur. Sentetik karantina kanıtı aynı run ve kuraldan bağlandı. İki eşzamanlı çağrıdan biri ekledi ve diğeri sıfır eklemeyle tekrarlandı. CLI tekrarı sıfır ekleme döndürdü. Kural sürümü değiştikten sonra Python yükleyicisi ilk yayın izini korudu. Çelişkili çok satırlı parti atomik olarak geri alındı.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 6 geçti, 0 başarısız, 0 atlandı • 22,304 sn |
| Opus sonrası odaklı koşu, aynı hedef | 6 geçti, 0 başarısız, 0 atlandı • 27,826 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Çevrimdışı koşu | 81 geçti, 0 başarısız, PostgreSQL gerektiren 62 test atlandı • 9,321 sn |
| Tam entegrasyon paketi, doğrulanmış aynı hedef | 143 geçti, 0 başarısız, 0 atlandı • 533,664 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-001 golden referansı

30 Eylül 2025 için sentetik toplam mevduat referansı 233,23 TRY'dir. Uygun iki hesabın orijinal bakiyeleri 125,10 TRY ve 3,46 USD'dir. Bir önceki iş gününün 31,25 MID kuru, USD bakiyesini fact satırında 108,13 TRY'ye çevirir.

Test, kaynak snapshot'larını raw ve staging üzerinden mevcut boyut ve fact yükleyicilerine verir. Test SQL'i, fact anahtarlarıyla Eylül ay sonu uygunluk filtresini uygular. Teknik ve kredi ürünü hesaplarının bakiyeleri fact'te tutulur ve toplamın dışında kalır. Ekim ay sonu ayrı ölçülür. Karantinalı parti ve kapanış tarihindeki bakiye fact yükleyicisinde reddedilir.

Opus incelemesinden sonra, USD hesabının rapor gününden sonraki kredi ürünü sınıflaması yükleme öncesinde oluşturuldu. Eylül sonucu hesap ve ürünün rapor günündeki sürümünü kullandı. Geç gelen Eylül ay sonu MID kuru tekrar sırasında ilk kurun tarihini, fact lineage'ını veya 233,23 TRY sonucunu değiştirmedi. Bu senaryo, ambar fact'leri üzerinde bir test SQL'i ile çalıştırıldı.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 4 geçti, 0 başarısız, 0 atlandı • 33,801 sn |
| Opus sonrası odaklı koşu, aynı hedef | 4 geçti, 0 başarısız, 0 atlandı • 33,952 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Çevrimdışı koşu | 81 geçti, 0 başarısız, PostgreSQL gerektiren 63 test atlandı • 12,512 sn |
| Tam entegrasyon paketi, doğrulanmış aynı hedef | 144 geçti, 0 başarısız, 0 atlandı • 541,031 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-002 golden referansı

31 Mayıs 2025 için sentetik brüt kredi bakiyesi 280,00 TRY'dir. USD kredinin 100 USD kullandırımından 20 USD anapara tahsilatı düşülür. Kalan 80 USD, 30 Mayıs MID kuru 2 ile 160,00 TRY eder. TRY kredinin 150 TRY kullandırımından 30 TRY anapara tahsilatı düşülür ve 120,00 TRY kalır. Faiz ve ücretler anapara hesabına girmez. Ay sonunda kapanan kredi 50 TRY anapara tahsilatıyla, kayıttan düşen kredi 10 TRY tahsilat ve 90 TRY write-off ile sıfırlanır. İki terminal satır fact'te korunur.

Test SQL'i yalnızca rapor ayının aktif kredi fact satırlarını toplar. Haziran başındaki ödeme ve kapanış girdileri mayıs fact yüklemesinden önce hazırdı. Mayıs satırı tarihsel kredi anahtarını ve eski şubeyi kullandı. Opus incelemesi sonrasında 1 TRY artık anapara bırakan write-off girdisinin reddi, dokuz kaynak snapshot'ının tam kümesi ve kur fact'inin ilk kaynak snapshot'ı doğrulandı. Geç gelen kur ve yeni dağıtım revizyonu ilk yayını değiştirmedi.

| Doğrulama | Sonuç |
|---|---|
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 3 geçti, 1 başarısız, 0 atlandı • 20,150 sn. Tarihsel test girdisine şube geçişi eklendi. |
| Bağımsız inceleme öncesi odaklı koşu, aynı hedef | 4 geçti, 0 başarısız, 0 atlandı • 21,276 sn |
| Opus sonrası odaklı koşu, aynı hedef | 4 geçti, 0 başarısız, 0 atlandı • 21,535 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Çevrimdışı koşu | 81 geçti, 0 başarısız, PostgreSQL gerektiren 63 test atlandı • 9,935 sn |
| Tam entegrasyon paketi, doğrulanmış aynı hedef | 144 geçti, 0 başarısız, 0 atlandı • 543,167 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-003 golden referansı

31 Mayıs 2025 için referans oranı %150'dir. Aktif kredilerin anaparası 100 USD ve 100 TRY, uygun mevduat 50 USD ve 100 TRY'dir. 30 Mayıs MID kuru 2 ile TRY toplamları sırasıyla 300,00 ve 200,00 olur. İki fact, aynı kaynak ve takvim ayı sonu için ayrı ayrı toplanır. Oran, testteki referans SQL ile doğrulanır.

Eksik ve sıfır mevduatla kredi toplamı 300,00 TRY kalır ve oran `NULL` döner. Teknik ve kredi ürünü hesapları payda dışında kalır. Haziran'da kapanan USD hesabı Mayıs'ın tarihsel sürümüyle dahil edilir. Daha eski ve daha yeni MID girdileri, farklı rapor tarihleri ve farklı kaynak filtresi sınandı. İki fact yükleyicisi `REPLAYED` döndürür, sıfır satır ekler ve oranı korur.

| Doğrulama | Sonuç |
|---|---|
| İlk test hedefi denetimi | `postgres-test` kapalıydı. Test başlamadı. |
| İlk odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 8 geçti, 1 hata, 0 atlandı • 53,454 sn. Mevduat ürünü ilk kataloğa taşındı. |
| Opus öncesi odaklı koşu, aynı hedef | 9 geçti, 0 başarısız, 0 atlandı • 53,146 sn |
| Opus sonrası ilk odaklı koşu, aynı hedef | 8 geçti, 1 hata, 0 atlandı • 53,161 sn. Kapanış girdisinde 31 Mayıs hesap snapshot'ı eklendi. |
| Opus sonrası KPI-003 koşusu, aynı hedef | 1 geçti, 0 başarısız, 0 atlandı • 11,754 sn |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 145 geçti, 0 başarısız, 0 atlandı • 522,749 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-004 PAR30 golden referansı

30 Haziran 2025 için sentetik PAR30 %50'dir. 30 gün geciken kredide 10 USD kısmi anapara tahsilatı sonrasında 20 USD vadesi geçmiş ve 90 USD toplam kalan anapara vardır. Haziran MID kuru 2 ile bu kredinin 180,00 TRY tutarındaki kalan anaparası paya girer. 29 gün geciken 150,00 TRY kredi ve gecikmesiz 30,00 TRY krediyle birlikte üç aktif kredinin toplamı 360,00 TRY'dir. Kayıttan düşen kredi fact'te sıfır bakiyeyle korunur ve aktif portföy sayısına dahil edilmez.

Testteki referans SQL aynı kaynak ve ay sonu için iki toplamı hesaplar. 31 Mayıs'ta 1,5 MID kuru ve 370,00 TRY aktif bakiye ile oran %0'dır. Portföyü bulunmayan kaynakta oran `NULL` döner. Haziran replay çağrısı sıfır yeni satır üretir ve yayımlanan bakiyeleri, gecikme alanlarını ve oranı korur.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 6 geçti, 0 başarısız, 0 atlandı • 37,659 sn |
| Opus sonrası odaklı koşu, aynı hedef | 6 geçti, 0 başarısız, 0 atlandı • 37,376 sn. Farklı dönem kurları ve aktif kredi adedi doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 146 geçti, 0 başarısız, 0 atlandı • 533,426 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-005 NPL golden referansı

31 Ağustos 2025 için sentetik NPL oranı %60'tır. 90 gün geciken kredide Haziran'daki 10 USD kısmi tahsilat sonrasında 30 USD vadesi geçmiş ve 90 USD toplam kalan anapara vardır. 29 Ağustos MID kuru 2 ile bu kredi NPL payına 180,00 TRY, 91 gün geciken kredi 60,00 TRY katkı verir. 89 gün geciken 150,00 TRY kredi PAR30'a dahildir. Aynı 400,00 TRY aktif portföyde toplam NPL ve PAR30 bakiyeleri sırasıyla 240,00 ve 390,00 TRY'dir. Kayıttan düşen kredinin bayrağı ve sıfır bakiyesi fact'te doğrulanır.

Haziran ve Temmuz için aktif portföy sırasıyla 382,50 ve 405,00 TRY, NPL oranı %0'dır. Temmuz PAR30 bakiyesi 395,00 TRY'dir. NPL bakiyesi üç ay sonunda da PAR30 bakiyesini aşmaz. Portföyü bulunmayan kaynak için oran `NULL` döner. Ağustos tekrarı sıfır satır ekler. Fact ölçüleri, kaynak satır numarası, yükleme anı ve oran korunur. Hesaplama testteki referans SQL ile doğrulanır.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 7 geçti, 0 başarısız, 0 atlandı • 64,501 sn |
| Opus sonrası odaklı koşu, aynı hedef | 7 geçti, 0 başarısız, 0 atlandı • 64,091 sn. Üç ay sonu, kur tarihi ve kayıttan düşme bayrağı doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 147 geçti, 0 başarısız, 0 atlandı • 559,947 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-006 Aktif Müşteri golden referansı

31 Ekim 2025 raporu İstanbul takvimine göre 2–31 Ekim dahil **4 tekil aktif müşteri** içerir. Alt sınırdaki ilk saniye ve üst sınırdaki son saniye dahildir. Bir saniye önceki ve sonraki işlemler pencere dışında kalır. İki hesap ve iki tarihsel müşteri anahtarına bağlı uygun işlemler aynı iş anahtarı altında bir kez sayılır.

Başarısız, iptal, sistem, ücret, finansal olmayan ve reversal olayları fact'te korunur ve temel uygunluk sayımına girmez. Rapor gününün sonunda terslenen orijinal çıkarılır. Aynı müşterinin başka bir uygun işlemi varsa müşteri aktif kalır. İstanbul saatiyle 1 Kasım 00.00'da terslenen orijinal 31 Ekim sonucunda korunur. Pencerenin ilerlediği 1 Kasım sonucu 3, eşleşmeyen kaynak sonucu 0 müşteridir. Üç extract tekrarda sıfır satır ekler ve fact lineage'ı korunur. Hesaplama testteki referans SQL ile doğrulanır.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 3 geçti, 0 başarısız, 0 atlandı • 23,720 sn |
| Opus sonrası odaklı koşu, aynı hedef | 3 geçti, 0 başarısız, 0 atlandı • 23,679 sn. Başka uygun işlemi bulunan müşteri ve reversal kesimi doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 148 geçti, 0 başarısız, 0 atlandı • 567,158 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-007 Dijital İşlem Payı golden referansı

İstanbul takvimine göre 5–6 Eylül 2025 aralığında, kesime kadar terslenen dijital orijinal çıkarıldığında beş uygun işlemin ikisi dijitaldir ve pay **%40** olur. Aynı `MOBILE` kodu 5 Eylül'de destekli, 6 Eylül'de dijital olan tarihsel kanal sürümüne bağlanır. İnternet, şube ve ATM işlemleri de kapsanır. Toplam işlem adedi dijital ve dijital olmayan adetlerin toplamıyla eşleşir.

7 Eylül 00.00'da terslenen şube işlemi 5–6 Eylül aralığında korunur. Aralık 7 Eylül'e uzatılınca bu işlem çıkar, yeni internet işlemi dahil olur ve pay 3/5 ile %60'a çıkar. 6–7 Eylül sonucu 3/4 ile %75'tir. Yalnızca başarısız işlem bulunan 8 Eylül'de sıfır payda SQL `NULL` verir. Tekrar yüklemeler sıfır satır ekler ve fact lineage'ını korur. Hesaplama testteki referans SQL ile doğrulanır.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 4 geçti, 0 başarısız, 0 atlandı • 29,439 sn |
| Opus sonrası odaklı koşu, aynı hedef | 4 geçti, 0 başarısız, 0 atlandı • 29,303 sn. Şube ve ATM sınıflarının paydaya katkısı doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 149 geçti, 0 başarısız, 0 atlandı • 570,875 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-008 Aylık Bakiye Büyümesi golden referansı

Mayıs–Haziran 2025 ay sonları arasında sentetik mevduat 200,00 TRY'den 250,00 TRY'ye çıkar ve **%25** büyür. Aktif kredi anaparası 300,00 TRY'den 240,00 TRY'ye iner ve **%20 azalır**. TRY ve USD kırılımlarının katkıları mevduat için +30,00 ve +20,00 TRY, kredi için −10,00 ve −50,00 TRY'dir. Katkılar döviz değerlemesi dahil toplam değişimle mutabıktır. Teknik ve kredi ürünü hesapları mevduat serisi dışında kalır.

Temmuz fact'leri yayımlanmadan Ağustos raporunda iki serinin önceki bakiyesi ve büyümesi `NULL` döner. Temmuz TRY ve USD mevduatı sıfır, kayıttan düşen iki kredinin bakiyesi sıfır olarak yayımlandığında Ağustos'ta mevduat ve kredi mutlak değişimleri 200,00 ve 60,00 TRY olur. Sıfır payda iki seride de `NULL` büyüme üretir. Ağustos'un yeni EUR kredisi kredi değişiminin tamamını açıklar. İki fact'teki tüm test snapshot'ları tekrarda sıfır satır ekler ve golden sonuçlar korunur. Hesaplama testteki referans SQL ile doğrulanır.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 8 geçti, 0 başarısız, 0 atlandı • 92,205 sn |
| Opus sonrası KPI-008 koşusu, aynı hedef | 1 geçti, 0 başarısız, 0 atlandı • 33,217 sn. Temmuz'da iki para biriminde sıfır bakiye ve Ağustos'ta yeni EUR katkısı doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 150 geçti, 0 başarısız, 0 atlandı • 601,162 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-009 İşlem Adedi ve Tutarı golden referansı

İstanbul takvimine göre 5–6 Eylül 2025 aralığında **4 uygun işlem ve 31,79 TRY brüt tutar** doğrulandı. Borç ve alacak hareketleri pozitif brüt TRY tutarıyla katkı verir. İki USD işlemi 5 Eylül MID kuru 1,5 ile satır bazında 1,55 ve 2,99 TRY'ye yuvarlanır. Aynı tutarlar internet kanalında 4,54 TRY olarak mutabıktır. Kanal ve durum kırılımları genel adedi ve tutarı verir. Başarısız, iptal, ücret, sistem ve reversal olayları sıfır katkı verir.

6 Eylül kesimine kadar terslenen dijital orijinal dışarıda kalır. 7 Eylül kesiminde terslenen şube orijinali çıkarılır ve yeni ATM işlemi dahil olur. Sonuç **4 işlem ve 29,29 TRY** olur. Uygun işlemi olmayan 8 Eylül test referansında 0 işlem ve 0 TRY üretir. Sonradan yüklenen 6 Eylül kuru yeni işleme uygulanır. Eşdeğer revizyon ve tekrar yükleme önceki işlem kurunu ve fact lineage'ını korur, sıfır satır ekler.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 5 geçti, 0 başarısız, 0 atlandı • 35,749 sn |
| Opus sonrası odaklı koşu, aynı hedef | 5 geçti, 0 başarısız, 0 atlandı • 36,174 sn. Eşdeğer revizyon ve aynı İstanbul günündeki yeni işlem doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 151 geçti, 0 başarısız, 0 atlandı • 605,570 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## Hafta 3 — Sentetik KPI-010 Veri Kalite Skoru golden referansı

Skor, her pipeline run ve veri seti için değerlendirilen kuralların satır geçme oranlarının önem ağırlıklı ortalamasıdır. Ağırlıklar Critical 5, High 3 ve Medium 1'dir. Değerlendirilmeyen kurallar iki toplama da girmez. KPI kataloğu, lineage matrisi ve makine okunabilir eşleme kalite çerçevesindeki formülle uyumludur.

Aynı gün ve veri setindeki iki sentetik koşu **%99,30** skor verir. İki karantina kaydıyla eşleşen kritik `CUS-002` hatası bulunan koşu `BLOCKED`, tolerans içi High ve Medium uyarıları bulunan koşu `WARN` döndürür. High eşiği aşıldığında **%99,60 ve `BLOCKED`**, tamamen geçen koşuda **%100 ve `PASS`** doğrulanır. Değerlendirme içermeyen koşu `NULL` skor ve karar verir. Bu kararlar fact sonuçlarından test referans SQL'i ile hesaplanır. Bloklu ve uyarılı sonuçların tekrar yüklemesi sıfır eklemeyle kural, karantina ve yükleme izini korur.

| Doğrulama | Sonuç |
|---|---|
| Opus öncesi odaklı koşu, doğrulanmış `postgres-test:55432` / `banking_dw_test` / `banking_test` | 7 geçti, 0 başarısız, 0 atlandı • 33,100 sn |
| Opus sonrası odaklı koşu, aynı hedef | 7 geçti, 0 başarısız, 0 atlandı • 33,159 sn. Skor kayıt sayılarından hesaplandı ve High eşik aşımı doğrulandı. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti |
| Tam entegrasyon paketi, aynı hedef | 152 geçti, 0 başarısız, 0 atlandı • 611,338 sn |

WF-1'in 181 günlük kullanıcı provası geçmiş kanıttır. Bu dilimde 181 günlük prova başlatılmadı.

## WF-1 dışında kalan dört kaynağın uçtan uca doğrulaması

181 günlük WF-1 raporundaki 15 veri seti ile 19 kaynak sözleşmesi karşılaştırıldı. `tests/test_supplemental_sources.py`, kalan `src_fx_rate`, `src_daily_account_balance`, `src_macro_indicator` ve `src_sector_benchmark` kaynaklarını iki sentetik revizyonla doğrular. Prova bir iş gününü, iki para birimini ve iki gösterge serisinin ikişer gözlem sürümünü kapsar. Kur ve bakiye aynı işlemde yüklenir. Sentetik USD kuru 31,125 iken 3,46 USD defter bakiyesi 107,69 TRY, −1,01 USD kullanılabilir bakiye −31,44 TRY olarak doğrulandı.

| Sentetik revizyon | JSONL dosyası | Raw satırı | Staging kabulü | Karantina | Yeni fact satırı |
|---|---:|---:|---:|---:|---:|
| Sağlıklı | 4 | 8 | 8 | 0 | 8 |
| Kusurlu | 4 | 8 | 3 | 5 | 0 |

Her revizyonun manifestindeki dosya kümesi, satır sayısı, bayt boyutu ve SHA-256 doğrulandı. Kusurlu revizyonda sıfır kur, yinelenen hesap bakiyesi ve boş gösterge birimleri beklenen karantina kurallarına bağlandı. Dört kaynağın fact yükleyicisi de karantina içeren revizyonu bütün olarak reddetti. Replay sıfır yeni raw ve fact satırı üretti. Snapshot kimlikleri, staging ve karantina satırları, fact satır sayıları ve ilk yüklemenin kaynak satırı bağlantıları korundu.

`postgres-test:55432 / banking_dw_test / banking_test` hedefinde ilk iki odaklı deneme test verisi kurulumunda başarısız oldu. Düzeltmelerden sonra odaklı test dört kaynak alt senaryosuyla geçti (11,067 sn). Opus incelemesinden sonra genişletilen kontrollerle aynı test yeniden geçti (11,332 sn, 0 atlanan). Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. 181 günlük WF-1 sonucu önceki kullanıcı koşusuna aittir.

29 Kasım 2026 kapanışında `scripts/run_tests.py --integration`, doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` hedefinde dört ek kaynağın testi dahil 153 testin tamamını 623,996 saniyede geçirdi (0 atlanan, 0 başarısız, 0 hata, çıkış kodu 0). Önceki oturumda kesilen koşu bu sayıya dahil edilmedi.

## dbt dönüşümleri — ilk dilim

KPI-001 için `analytics_test.kpi_001_monthly_deposits` görünümü, kaynak sistem ve takvim ay sonu başına uygun mevduat hesaplarının sayısını ve TRY defter bakiyesi toplamını verir. Model dört mevcut ambar tablosunu okur. Hesap ve ürün uygunluğu, bakiye fact'indeki tarihsel boyut anahtarlarından gelir.

`python scripts/build_dbt.py --test-db`, port 55432 ile Compose küme kimliğini, veritabanını ve rolü doğruladıktan sonra dbt'yi çalıştırır. Yanlış port denemesinde 55433 bağlantı kurulmadan reddedildi. İlk odaklı golden test 53,991 saniyede geçti. Eylül için 2 hesap ve 233,23 TRY, ekim için 1 hesap ve 10.000,00 TRY doğrulandı. Replay her iki ayın sonucunu korudu.

Neon ön okumayı, Carbon mimari ikinci görüşü, Opus bağımsız kod incelemesini yaptı. İnceleme sonrasında dbt profili doğrulanmış bağlantı ayarlarını kullanacak şekilde düzenlendi. dbt oturumunda ayrıca küme kimliği, veritabanı ve rol denetleniyor. Kaynak ve ay sonu tekilliği ile sentetik etiket için veri testleri eklendi.

Ara odaklı koşu, Windows geçici çalıştırıcı oluştururken erişim hatası verdi (1 hata, 16,432 sn). dbt için ayrı ve kalıcı Python 3.12 ortamı kuruldu. Son odaklı koşuda 1 golden test 52,367 saniyede geçti (0 atlanan). Aynı koşuda dbt 1 bağlantı kontrolünü, 1 görünüm kurulumunu ve 7 veri testini tamamladı. Golden karşılaştırma, sentetik satırları oluşturan işlemin içinde görünüm üzerinden yapıldı. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Kapanışta `scripts/run_tests.py --integration` doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 153/153 testi 655,809 saniyede geçirdi (0 hata, 0 başarısız, 0 atlanan, çıkış kodu 0). Bu koşu dbt görünümünü yeniden kurdu ve aynı golden sonuçları doğruladı. 181 günlük prova bu aşamada başlatılmadı.

## dbt dönüşümleri — KPI-002 aylık brüt kredi bakiyesi

`analytics_test.kpi_002_monthly_gross_loan_balance` kaynak sistem ve takvim ay sonu başına uygun kredi sayısını ve sentetik TRY anapara bakiyesini döndürür. Kredi durumu ve çevrilmiş anapara aylık fact'ten gelir. Mayıs 2025 golden sonucu 2 kredi ve 280,00 TRY'dir. Sonraki gün kapanan kredi mayıs sonucuna dahildir. Geç kur ve tahsis revizyonuyla tekrar yükleme sıfır satır ekledi. Görünüm sonucu ve fact kaynak bağlantıları korundu.

Opus incelemesi sonrası dbt tekillik kontrolü fact girdisinde kaynak sistem, kredi kimliği ve snapshot tarihine taşındı. Sentetik etiket için izinli değer kontrolü eklendi. İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı golden test önce 60,252, inceleme sonrasında 62,391 saniyede geçti. Son dbt koşusunda iki görünüm, bir bağlantı kontrolü ve 14 veri testi tamamlandı. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Kapanışta `scripts/run_tests.py --integration` doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 153/153 testi 732,642 saniyede geçirdi (0 hata, 0 başarısız, 0 atlanan, çıkış kodu 0). 181 günlük prova bu aşamada başlatılmadı.

## dbt dönüşümleri — KPI-003 aylık kredi/mevduat oranı

`analytics_test.kpi_003_monthly_loan_to_deposit_ratio`, KPI-001 ve KPI-002'yi kaynak sistem ve takvim ay sonu üzerinden birleştirir. Tek bileşeni bulunan aylar görünür. Eksik bileşende veya sıfır mevduatta oran `NULL` olur. Mayıs 2025 sentetik golden sonucu 300,00 TRY kredi, 200,00 TRY mevduat ve 1,50 orandır. İki fact yüklemesinin tekrarı sıfır yeni satır ekledi ve oranı korudu.

İlk odaklı golden test 76,732 saniyede geçti. dbt üç görünümü, bir bağlantı kontrolünü ve 17 veri testini tamamladı. Opus kota sınırına ulaştı ve Carbon zaman aşımına uğradı. Neon bağımsız incelemeyi tamamladı. İnceleme sonrası sentetik etiket bileşenlerden türetildi ve etiket kontrolleri eklendi. Oran, katalogdaki sıfır veya eksik payda kuralını ve sayısal bölmeyi korur.

İnceleme sonrası odaklı golden test 74,771 saniyede geçti. dbt üç görünümü, bir bağlantı kontrolünü ve 19 veri testini tamamladı. Kapanışta `scripts/run_tests.py --integration`, doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 153/153 testi 807,172 saniyede geçirdi (0 hata, 0 başarısız, 0 atlanan, çıkış kodu 0). 181 günlük prova bu aşamada başlatılmadı.

## dbt dönüşümleri — KPI-004 aylık PAR30

`analytics_test.kpi_004_monthly_par30` kaynak sistem ve takvim ay sonu başına sentetik brüt kredi bakiyesini, 30 gün ve üzeri geciken aktif kredilerin kalan TRY anaparasını ve PAR30 oranını gösterir. Mayıs 2025 golden sonucu 0,00 / 370,00 TRY (%0), haziran sonucu 180,00 / 360,00 TRY (%50) oldu. Tekrar yükleme sıfır yeni satır ekledi ve iki ayın görünüm sonucunu korudu. dbt veri testleri satır tekilliğini, sentetik etiketi ve KPI-002 ile brüt bakiye ve oran mutabakatını denetler.

`gemini-4-neon-medium` bağımsız incelemesini tamamladı. İnceleme sonrası sıfır brüt bakiyede `NULL` oran ve uygun kredi kalmadığında satır oluşmaması, geri alınan test verisiyle doğrulandı. Son odaklı koşu doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 100,062 saniyede geçti. dbt dört görünümü, bir bağlantı kontrolünü ve 27 veri testini tamamladı. Aynı hedefte `scripts/run_tests.py --integration` tam paketi 943,841 saniyede 153/153 testi geçti (0 başarısız, 0 hata, 0 atlanan, çıkış kodu 0). 181 günlük prova bu aşamada başlatılmadı.

## dbt dönüşümleri — KPI-005 aylık NPL

`analytics_test.kpi_005_monthly_npl` kaynak sistem ve takvim ay sonu başına sentetik brüt kredi bakiyesini, 90 gün ve üzeri geciken terkin edilmemiş aktif kredilerin kalan TRY anaparasını ve NPL oranını gösterir. Haziranda 0,00 / 382,50 TRY, temmuzda 0,00 / 405,00 TRY, ağustosta 240,00 / 400,00 TRY (%60) doğrulandı. Tekrar yükleme sıfır satır ekledi, fact lineage'ını ve görünüm sonucunu korudu. Sıfır brüt bakiyede oran `NULL`, uygun kredi kalmadığında ay satırı yoktur.

İlk odaklı golden test doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 178,842 saniyede geçti. dbt beş görünümü, bir bağlantı kontrolünü ve 35 veri testini tamamladı. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

`gemini-4-neon-medium` bağımsız incelemeyi tamamladı. İnceleme sonrası PAR30 mutabakatına eksik bakiye kontrolleri eklendi ve model açıklamasında terkin koşulu belirtildi. Kapanışta `scripts/run_tests.py --integration`, aynı izole hedefte 153/153 testi 1.288,086 saniyede geçirdi (0 başarısız, 0 hata, 0 atlanan, çıkış kodu 0). Güncellenen dbt testleri ve KPI-005 golden senaryosu bu koşuda tekrar geçti. 181 günlük prova bu aşamada başlatılmadı.

## dbt dönüşümleri — KPI-006 günlük aktif müşteri

`analytics_test.kpi_006_daily_active_customers`, kaynak sistem başına ilk ve son işlem tarihi arasındaki her İstanbul takvim günü için bir satır verir. Rapor günü dahil 30 günde en az bir uygun işlemi olan müşterileri iş anahtarıyla tekilleştirir. Aynı kaynaktaki ters işlem, kendi gününden itibaren orijinali sayımdan çıkarır. Kapsam içindeki günlerde uygun müşteri yoksa sonuç 0 olur. Aylık rapor için takvim ay sonları seçilir.

Sentetik golden senaryoda 31 Ekim 2025 için ters işlemler uygulanmadan önce 5, aynı günkü ters işlemlerden sonra 4 müşteri doğrulandı. Ertesi gün işlenen ters işlem önceki tarihi değiştirmedi. 1 Kasım için 3, işlem kaydı bulunmayan 2 Kasım için 2, 30 Kasım için 1 ve 1 Aralık için 0 müşteri doğrulandı. Dört snapshot'ın replay'i sıfır yeni fact satırı ekledi ve ilk yüklemenin lineage'ını korudu.

Odaklı golden test, doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 133,258 saniyede geçti (0 atlanan). dbt bir küme kontrolünü, altı görünümü ve 41 veri testini tamamladı. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

`gemini-4-neon-medium` inceleme sonucu döndürmedi ve `gemini-4-carbon-medium` zaman aşımına uğradı. Bağımsız dış inceleme tamamlanamadı. SQL, mevcut golden referans ve fact kısıtları karşısında doğrudan incelendi.

Kapanışta `scripts/run_tests.py --integration` aynı izole hedefte 153/153 testi 1.313,929 saniyede geçti (0 başarısız, 0 hata, 0 atlanan, çıkış kodu 0). KPI-006 golden senaryosu ve dbt veri testleri bu koşuda tekrar geçti. 181 günlük prova başlatılmadı.

## dbt dönüşümleri — KPI-007 dijital işlem payı

`analytics_test.kpi_007_digital_transaction_counts`, kaynak sistem, işlem günü ve varsa ters işlem günü başına sentetik dijital, dijital olmayan ve genel uygun işlem adetlerini verir. Rapor aralığının her iki sınırı dahildir. Seçilen aralığın son gününe kadar terslenen orijinaller çıkarıldıktan sonra, dijital adet toplamı toplam uygun adede bölünür. Payda sıfır olduğunda pay `NULL` olur. Kanal sınıfı orijinal işlemin tarihsel kanal anahtarından gelir. Rapor sorgusu README'de yer alır.

Sentetik golden senaryoda 5–6 Eylül 2025 için 2/5 (%40), 5–7 Eylül için 3/5 (%60) ve 6–7 Eylül için 3/4 (%75) doğrulandı. 8 Eylül'de uygun işlem adedi 0 ve pay `NULL` oldu. Replay sıfır yeni fact satırı ekledi, kaynak bağlantılarını ve görünümdeki tüm adet gruplarını korudu.

Odaklı golden test, doğrulanmış `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 144,651 saniyede geçti (0 atlanan). dbt bir küme kontrolünü, yedi görünümü ve 49 veri testini tamamladı. Sözleşme denetimi 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. `gemini-4-neon-medium` bağımsız SQL incelemesini bulgusuz tamamladı.

Kapanışta `scripts/run_tests.py --integration` aynı izole hedefte 153/153 testi 1.548,336 saniyede geçti (0 başarısız, 0 hata, 0 atlanan, çıkış kodu 0). KPI-007 golden senaryosu ve dbt veri testleri bu koşuda tekrar geçti. 181 günlük prova başlatılmadı.

## dbt dönüşümleri — KPI-008 aylık bakiye büyümesi

`analytics_test.kpi_008_monthly_balance_growth`, kaynak sistem ve takvim ay sonu başına `DEPOSIT` ve `LOAN` serilerini ayrı verir. Cari veya bir önceki takvim ay sonunda gözlem varsa satır üretir. Eksik stok `NULL`, yayımlanmış ve uygun kredisi kalmamış stok sıfırdır. Bir bakiye eksikse mutlak değişim ve büyüme `NULL`; önceki bakiye sıfırsa mutlak değişim hesaplanır, büyüme `NULL` kalır.

Sentetik golden senaryoda Haziran 2025 mevduatı 200 TRY'den 250 TRY'ye (%25), kredi bakiyesi 300 TRY'den 240 TRY'ye (−%20) gitti. Temmuz gözlemi eksikken Ağustos oranı `NULL` kaldı. Temmuz sıfırla yayımlandığında Ağustos değişimleri 200 ve 60 TRY oldu, oranlar `NULL` kaldı. Replay yeni fact satırı eklemedi ve görünüm sonuçlarını korudu.

| Doğrulama | Sonuç |
| --- | --- |
| İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı KPI-008 | 1/1 geçti, 0 atlama, 181,945 sn. Tek tam dbt build içinde 8 görünüm, 56 veri testi ve 1 küme kontrolü geçti. |
| Aynı hedefte `scripts/run_tests.py --integration` | 153/153 geçti, 0 başarısız, 0 hata, 0 atlama, 772,205 sn, çıkış kodu 0. Sayaçlar tek dbt başlangıcı ve tek başarılı tamamlanma gösterdi. 8 görünüm, 56 veri testi ve 1 küme kontrolü birer kez geçti. |
| Sözleşme denetimi | 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti. |
| Bağımsız inceleme | `gemini-4-neon-medium` düzeltme gerektiren bulgu bildirmedi. İstemde eksik görünen tırnaklar kaynakta ve başarılı çalıştırmada doğrulandı. |

Sekiz dbt tabanlı golden test ortak yardımcı üzerinden ilk build sonucunu paylaşır. 181 günlük prova başlatılmadı.

## dbt dönüşümleri — KPI-009 işlem adedi ve tutarı

`analytics_test.kpi_009_daily_transaction_activity`, kaynak sistem, İstanbul işlem günü, varsa ters işlem günü, tarihsel kanal ve işlem durumu başına sentetik uygun işlem adedini ve brüt TRY tutarını verir. Rapor, ters işlem kesimini aralığın bitiş gününe göre toplamlara uygular. Kanal ve durum kırılımlarında sıfır değerli gruplar korunur. Brüt tutar, fact üzerinde işlem başına hesaplanan yönsüz TRY tutarını kullanır.

Sentetik golden senaryoda 5–6 Eylül 2025 için 4 işlem ve 31,79 TRY, 7 Eylül kesiminde 4 işlem ve 29,29 TRY doğrulandı. Kanal ve durum kırılımları, sıfır sonuçlar, kur yuvarlaması, eşdeğer revizyon ve replay kontrolleri geçti. Replay yeni satır eklemedi ve mevcut sonuçları korudu.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı test 1/1 (181,990 sn), tam paket 153/153 (789,552 sn) geçti. Her koşuda tek tam dbt build, 9 görünüm, 65 veri testi ve 1 küme kontrolü tamamlandı. Tam pakette 0 başarısız, 0 hata, 0 atlama ve çıkış kodu 0 kaydedildi. Sözleşme denetiminde 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti. `gemini-4-neon-medium` SQL incelemesinde bulgu bildirmedi. 181 günlük prova başlatılmadı.

## dbt dönüşümleri — KPI-010 veri kalite skoru

`analytics_test.kpi_010_data_quality_score`, kural sonucu kaydı bulunan her pipeline çalıştırması ve veri seti için değerlendirilmiş kural adedini, önem ağırlığı toplamını ve ağırlıklı geçme yüzdesini verir. Yayın kararı saklanan engel ve uyarı sonuçlarından öncelik sırasıyla `BLOCKED`, `WARN` veya `PASS` olarak türetilir. Engel varsa kural kodları sıralı listelenir. Bütün kurallar değerlendirilmemişse skor ve karar `NULL` olur.

Sentetik golden senaryoda kritik hata ve tolerans içi uyarı taşıyan iki ayrı koşu aynı %99,30 skoru üretti ve sırasıyla `BLOCKED` ve `WARN` verdi. High eşik aşımı %99,60 ve `BLOCKED`, temiz koşu %100 ve `PASS` verdi. Değerlendirilmemiş koşu `NULL` kaldı. Replay yeni kural sonucu eklemedi, skor, karar ve kaynak izini korudu.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı test 1/1 (196,125 sn), tam paket 153/153 (809,506 sn) geçti. Her süreçte tek tam dbt build, 10 görünüm, 73 veri testi ve 1 küme kontrolü tamamlandı. Tam pakette 0 başarısız, 0 hata, 0 atlama ve çıkış kodu 0 kaydedildi. Sözleşme denetiminde 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo geçti. `gemini-4-neon-medium` incelemesinin değerlendirilmemiş `WARN` olasılığı, değerlendirme sıfırken `NOT_EVALUATED` üreten ambar sütunu ve golden test ile kapatıldı. 181 günlük prova başlatılmadı.

## REC-005 ödeme ve dağıtım mutabakatı

Tamamlanmış ödeme dağıtımı yüklemeleri için migration 026, ödeme ve para birimi başına staging tutarını ve beklenen dağıtım adedini fact ile karşılaştıran `audit.payment_allocation_discrepancy` görünümünü ekledi. dbt tekil testi görünümdeki her farkı hata sayar. Ürün bazlı yayın kararı ve eksik yükleme/güncellik denetimleri sonraki dilimlerdedir.

İzole test hedefinde odaklı test 1/1 geçti (11,416 sn). Sentetik örnekte 0,01 fark kabul edildi; 0,02 fark ve tek fact satırı eksik ikinci ödeme ayrı ayrı raporlandı. Aynı yüklemenin replay'i sıfır yeni satır üretti. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon incelemesindeki olası NULL, yinelenen ödeme ve yükleme anahtarı riskleri 003/021 migration kısıtları, atomik yükleme ve replay testiyle karşılaştırıldı. Bu dilimde 181 günlük prova başlatılmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (810,206 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build içinde 10 görünüm, 74 veri testi ve 1 küme doğrulaması tamamlandı.

## REC-002 günlük bakiye mutabakatı

Migration 027 ve dbt veri testi, tamamlanmış günlük bakiye yüklemelerinde staging ile fact'i snapshot, bakiye tarihi ve özgün para birimi bazında karşılaştırır. Adet için tam eşitlik, defter ve kullanılabilir bakiye toplamları için 0,01 dahil tolerans uygulanır. Aynı fact satırlarını yeniden kullanan kaynak revizyonları da doğrulanır.

Odaklı test 1/1 geçti (11,219 sn). Sentetik örnekte 0,01 fark kabul edildi. 0,02 kullanılabilir bakiye farkı ve eksik TRY satırı iki kaynak revizyonunda da raporlandı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon incelemesindeki tekrar, NULL ve mükerrerlik varsayımları atomik yükleme, birincil anahtar, NOT NULL ve UNIQUE kısıtlarıyla karşılaştırıldı. Kontrol, staging'deki bakiye kapsamını izler. Fact'ten staging'e doğru ters yönlü anahtar denetimi ayrı kapsamdır. 181 günlük prova başlatılmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (809,384 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 75 veri testi ve 1 küme doğrulaması tamamladı. REC-002 dbt testi sıfır fark satırıyla geçti.

## REC-003 işlem adedi ve imzalı tutar mutabakatı

Migration 028 ve dbt veri testi, tamamlanmış işlem yüklemelerinde staging ve fact işlem adetlerini ve imzalı tutar toplamlarını snapshot, İstanbul işlem günü, durum ve özgün para birimi bazında karşılaştırır. Adet tam eşit olmalıdır. Tutar için 0,01 sınırı dahildir. Fact satırını yeniden kullanan revizyonlar ve yalnızca fact tarafında oluşan gruplar kapsanır.

İzole hedefte odaklı test 1/1 geçti (11,256 sn). Sentetik örnekte 0,01 fark kabul edildi. 0,02 fark, sıfır tutarlı eksik işlem ve yanlış tarihe taşınan işlemin oluşturduğu iki grup farkı her iki revizyonda da raporlandı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon incelemesindeki NULL, tarih tipi, boyut anahtarı ve işlem yönü varsayımları şema ve kaynak sözleşmesiyle doğrulandı. Kontrol toplulaştırılmış tutarları karşılaştırır. Aynı grupta birbirini sıfırlayan satır düzeyi farklar yükleyicinin satır eşitliği kontrolünün kapsamındadır. 181 günlük prova başlatılmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (813,508 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 76 veri testi ve 1 küme doğrulaması tamamladı. REC-003 dbt testi sıfır fark satırıyla geçti.

## REC-004 ay sonu kredi anaparası mutabakatı

Migration 029 ve dbt veri testi, tamamlanmış ay sonu yüklemesinde sabitlenen ödeme dağıtımları ve terkinlerden anaparayı yeniden hesaplar. Ay sonu ve özgün para birimi bazında adet, özgün anapara ve TRY anapara toplamları karşılaştırılır. Özgün tutarda 0,01 dahil, TRY tutarında `max(0,01, |beklenen| × 10⁻⁸)` toleransı uygulanır.

İzole hedefte odaklı test 1/1 geçti (209,810 sn, dbt build dahil). Sentetik örnekte 0,01 fark kabul edildi. 0,02 fark, silinen sıfır bakiyeli kredi ve sadece TRY toplamını etkileyen referans kur farkı yakalandı. Daha yeni kur ve ödeme revizyonları ilk yüklemenin replay sonucunu değiştirmedi. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon incelemesindeki NULL ve tekillik varsayımları kolon kısıtları, üretilen tutarlar ve yükleyicinin kaynak kontrolleriyle doğrulandı. Görünüm kayıtlı kur tarihini esas alır. Kur tarihi seçimi ve birbirini dengeleyen satır farkları yükleyicinin doğrulama kapsamındadır. 181 günlük prova başlatılmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (860,641 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 77 veri testi ve 1 küme doğrulaması tamamladı.

## REC-006 KPI-001 fact–mart mutabakatı

KPI-001 dbt veri testi, uygun ay sonu fact satırlarını hesap başına toplar ve kaynak sistem ile ay sonu bazında hesap adedini ve TRY defter bakiyesi toplamını martla karşılaştırır. Adet tam eşit olmalıdır. Tutar için `max(0,01, |beklenen| × 10⁻⁸)` sınırı dahildir.

İzole hedefte odaklı test 1/1 geçti (210,672 sn, dbt build dahil). Sentetik örnekte sağlıklı mart ve 0,01 fark kabul edildi. Derlenen dbt sorgusu 0,02 farkı, eksik ayı ve fazla ayı ayrı ayrı raporladı. Mart görünümüne uygulanan test değişiklikleri geri alındı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon incelemesinde engelleyici bulgu çıkmadı. Tarih ve teknik hesap varsayımları hesap boyutu kısıtlarıyla doğrulandı. 181 günlük prova başlatılmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (814,973 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 78 veri testi ve 1 küme doğrulaması tamamladı.

## REC-006 KPI-002 fact–mart mutabakatı

KPI-002 dbt testi, kaynak sistem ve takvim ay sonu bazında aktif ve terkin edilmemiş benzersiz kredi adedini ve TRY kalan anaparayı fact'ten hesaplayıp martla karşılaştırır. Adet tam eşleşir. TRY farkı için `max(0,01, |beklenen| × 10⁻⁸)` sınırı dahildir. Eksik, fazla ve yinelenen mart satırları ile NULL mart tutarı fark olarak döner.

Odaklı sentetik golden test 1/1 geçti (213,675 sn, dbt build dahil). Sağlıklı sonuç ve 0,01 TRY fark kabul edildi. 0,02 TRY fark, adet uyuşmazlığı, NULL tutar ve eksik, fazla veya yinelenen ay satırları yakalandı. Mart görünümüne uygulanan test değişikliklerinin geri alındığı doğrulandı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Bağımsız Neon (`gemini-4-neon-medium`) incelemesindeki beklenen TRY tutarının NULL kalması olasılığı migration 020 ile karşılaştırıldı. Üretilen TRY tutarının iki girdisi de `NOT NULL` olduğundan mevcut şemada bu durum oluşamaz.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (818,175 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 79 veri testi ve 1 küme doğrulaması tamamladı. 181 günlük prova başlatılmadı.

## REC-006 KPI-003 fact–mart mutabakatı

KPI-003 dbt testi, kaynak sistem ve takvim ay sonu bazında kredi ve mevduat fact'lerinden TRY payı, TRY paydayı ve kredi/mevduat oranını hesaplayıp martla karşılaştırır. İki tutar için `max(0,01, |beklenen| × 10⁻⁸)`, oran için mutlak `10⁻⁸` sınırı dahildir. Tek bileşenli aylar korunur. Eksik bileşende veya sıfır mevduatta oran NULL olmalıdır.

Odaklı sentetik golden test 1/1 geçti (228,232 sn, dbt build dahil). Sağlıklı, tek bileşenli ve sıfır mevduatlı sonuçlar ile üç tolerans sınırı kabul edildi. Tutar ve oran farkları, beklenmeyen NULL değerler ve eksik, fazla veya yinelenen satırlar yakalandı. Test görünümündeki değişiklikler geri alındı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Bağımsız Neon (`gemini-4-neon-medium`) incelemesinde bulgu çıkmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (877,661 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 80 veri testi ve 1 küme doğrulaması tamamladı. 181 günlük prova başlatılmadı.

## REC-006 KPI-004 fact–mart mutabakatı

KPI-004 dbt testi, kaynak sistem ve takvim ay sonu bazında aktif, terkin edilmemiş kredilerin TRY brüt bakiyesini ve en az 30 gün gecikmiş kredilerin TRY kalan anaparasını fact'ten toplar. İki tutarda `max(0,01, |beklenen| × 10⁻⁸)`, oranda mutlak `10⁻⁸` sınırı dahildir. Riskli kredi yoksa pay sıfır, brüt bakiye sıfırsa oran NULL olmalıdır.

Odaklı sentetik golden test 1/1 geçti (230,497 sn, dbt build dahil). 29 ve 30 günlük eşik, riskli kredi içermeyen ve sıfır bakiyeli portföyler ile aktif kredisi olmayan ay doğrulandı. Tolerans sınırları kabul edildi. Kendi içinde tutarlı yanlış risk bakiyesi, ayrı portföy ve oran farkları, NULL uyumsuzlukları ve eksik, fazla veya yinelenen satırlar yakalandı. Test değişikliklerinin geri alındığı doğrulandı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Bağımsız Neon (`gemini-4-neon-medium`) incelemesindeki beklenen tutarın NULL kalması olasılığı migration 020 ile karşılaştırıldı. TRY tutarı iki zorunlu girdiden üretildiği ve gruplar en az bir fact satırı içerdiği için bu durum mevcut şemada oluşamaz.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (862,344 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 81 veri testi ve 1 küme doğrulaması tamamladı. 181 günlük prova başlatılmadı.

## REC-006 KPI-005 fact–mart mutabakatı

KPI-005 dbt testi, kaynak sistem ve takvim ay sonu bazında aktif, terkin edilmemiş kredilerin TRY brüt bakiyesini ve proje içi 90 gün gecikme eşiğine ulaşan kredilerin TRY kalan anaparasını fact'ten toplar. İki tutarda `max(0,01, |beklenen| × 10⁻⁸)`, oranda mutlak `10⁻⁸` sınırı dahildir. Eşiğe ulaşan kredi yoksa pay sıfır, brüt bakiye sıfırsa oran NULL olmalıdır.

Odaklı sentetik golden test 1/1 geçti (252,109 sn, dbt build dahil). 89/90/91 günlük senaryolar, sıfır NPL bakiyesi, sıfır portföy, aktif kredisi olmayan ay ve tolerans sınırları doğrulandı. Kendi içinde tutarlı yanlış NPL bakiyesi ve oranı, tutar ve oran farkları, NULL uyumsuzlukları, eksik, fazla ve yinelenen satırlar yakalandı. Test değişikliklerinin geri alındığı doğrulandı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Bağımsız Neon (`gemini-4-neon-medium`) incelemesinde bulgu çıkmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (870,468 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 82 veri testi ve 1 küme doğrulaması tamamladı. 181 günlük prova başlatılmadı.

## REC-006 KPI-006 fact–mart mutabakatı

KPI-006 dbt testi, her kaynak sistemin ilk ve son işlem tarihi arasındaki İstanbul takvim günleri için işlem fact'inden günlük aktif müşteri adedini hesaplar. Rapor günü dahil 30 günlük pencerede uygun işlemler seçilir. Aynı kaynaktaki ters işlem, kendi gününden itibaren orijinali hariç tutar. Müşteriler iş anahtarıyla tekilleştirilir, uygun müşteri bulunmayan kapsamdaki günlerde sıfır beklenir. Adet tam eşleşmeli ve her gün için tek satır olmalıdır.

Odaklı sentetik golden test 1/1 geçti (223,521 sn, dbt build dahil). Pencere sınırları, aynı ve ertesi gün ters işlemler, ayrı hesap ve SCD sürümlerinde müşteri tekilleştirmesi, işlem kaydı olmayan gün ve sıfır müşteri günü doğrulandı. Bir adet fark, NULL, yinelenen gün, eksik sıfır günü ve kapsam dışından eklenen gün yakalandı. Test görünümündeki değişiklikler geri alındı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Bağımsız Neon (`gemini-4-neon-medium`) incelemesinde bulgu çıkmadı.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (867,602 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 83 veri testi ve 1 küme doğrulaması tamamladı. 181 günlük prova başlatılmadı.

## REC-006 KPI-007 fact–mart mutabakatı

KPI-007 dbt testi, kaynak sistem, İstanbul işlem günü ve varsa ters işlem günü bazında dijital, dijital olmayan ve toplam uygun işlem adetlerini fact'ten hesaplar. Adetler tam eşleşmeli ve her gün çifti için tek satır bulunmalıdır. Dijital sınıf, işleme bağlanan kanal sürümünden alınır. Tarih aralığının payı marttaki adetlerden türetilir. Kesim gününde veya öncesinde terslenmiş işlemler hariç tutulur ve payda sıfırsa oran NULL olur.

İlk odaklı koşumda 84 dbt veri testi geçti. Golden test, hata enjeksiyonu senaryolarında eksik kopya adedi parametresi nedeniyle hata verdi. Parametre düzeltildikten sonra odaklı sentetik golden test 1/1 geçti (224,842 sn, dbt build dahil). Tarihsel kanal, farklı kesim tarihleri ve sıfır payda doğrulandı. Dengeli görünen yanlış kanal dağılımı, yanlış toplam, NULL adet, eksik ve yinelenen terslenmemiş grup ile yanlış ters işlem günü yakalandı. Test görünümündeki değişiklikler geri alındı. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon (`gemini-4-neon-medium`) üç bulgu bildirdi. Marttan bağımsız hesap, sözleşmede öngörülen tarihsel fact kanal anahtarını kullanır. Eksik boyut bağlantısı ve NULL dijital sınıf senaryoları migration 018 ve 006 kısıtlarıyla karşılaştırıldı. Fact'in zorunlu yabancı anahtarları ve pozitif kanal üyesinin sınıf zorunluluğu bu senaryoları engeller.

Tam entegrasyon paketi `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 153/153 geçti (864,282 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). Tek dbt build 10 görünüm, 84 veri testi ve 1 küme doğrulaması tamamladı. 181 günlük prova başlatılmadı.

## REC-006 KPI-008 fact–mart mutabakatı

KPI-008 için mevduat ve kredi fact'lerinden hesaplanan önceki bakiye, cari bakiye, değişim ve büyüme oranı martla karşılaştırıldı. Odaklı sentetik golden test izole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 1/1 geçti (254,538 sn). Eksik ay, gözlenmiş sıfır ve tekrar yükleme doğru sonuç verdi. Sekiz senaryoda tolerans sınırı kabul edildi ve yedi kasıtlı hata yakalandı. dbt build 10 görünüm, 85 veri testi ve bir küme doğrulamasıyla geçti. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Bağımsız Neon incelemesindeki dönem sınırı, sıfır ve NULL yorumları mevcut sözleşmelerle karşılaştırıldı. KPI-008, önceki ayda gözlem varsa cari ayı da kapsar. Uygun mevduat gözlemi bulunmayan ayda mevduat bakiyesi NULL kalır. Kredi gözlemi varsa ve uygun kredi yoksa kredi bakiyesi sıfırdır. Migration 012 ve 017 hesaba ilişkin tarih ve teknik hesap kısıtlarını sağlar. Migration 020 terkin bayrağını zorunlu kredi durumundan türetir. Dolu küme ve eksik mart satırı odaklı testte doğrulandı.

Tam entegrasyon paketi aynı izole hedefte 153/153 geçti (844,204 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). 181 günlük prova başlatılmadı.

## REC-006 KPI-009 fact–mart mutabakatı

İşlem fact'inden kaynak sistem, İstanbul işlem günü, varsa ters işlem günü, tarihsel kanal ve işlem durumu başına uygun işlem adedi ve yönsüz brüt TRY tutarı yeniden hesaplandı. Sentetik golden test izole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde 1/1 geçti (229,966 sn). Bir kuruşluk tolerans sınırı kabul edildi. Yanlış tutar, yanlış adet, NULL tutar, değişmiş ters işlem günü, eksik ve yinelenen sıfır grubu yakalandı. Görünüm değişiklikleri geri alındı ve temiz mutabakatta sıfır fark görüldü. dbt build 86 veri testi, 10 görünüm ve 1 küme kontrolüyle geçti. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Bağımsız Neon incelemesinde üç olasılık bildirildi. Migration 018, TRY tutarını zorunlu tutar ve kurdan üretir. İşlem ve ters işlem tarihi ile kanal için pozitif, zorunlu yabancı anahtarlar kullanır. Migration 008 pozitif tarih anahtarında dolu takvim gününü zorunlu kılar. Bu kısıtlar, bildirilen NULL fact tutarını, eksik boyut bağlantısını ve eşleşmeyen ters işlem tarihini engeller.

Tam entegrasyon paketi aynı izole hedefte 153/153 geçti (834,790 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). 181 günlük prova başlatılmadı.

## REC-006 KPI-010 fact–mart mutabakatı

Koşu ve veri seti başına kural adedi, değerlendirilen ağırlık, kalite skoru, yayın kararı ve engelleyici kural listesi fact ile karşılaştırıldı. Odaklı sentetik golden test `postgres-test:55432 / banking_dw_test / banking_test` üzerinde 1/1 geçti (225,182 sn). %99,30 skorlu iki koşuda BLOCKED ve WARN kararları, değerlendirilmemiş koşuda NULL skor ve karar, tekrar yüklemede sıfır yeni satır ve korunmuş lineage doğrulandı. Tolerans sınırında fark raporlanmadı. Dokuz kasıtlı hata yakalandı. Görünüm geri alındıktan sonra sıfır fark doğrulandı. dbt build 87 veri testi, 10 görünüm ve 1 küme kontrolüyle geçti. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti.

Bağımsız Neon incelemesinde gündeme gelen sınır durumları migration 014 ve 024 ile karşılaştırıldı. Fact, başarısız adedi 0 ile değerlendirilen adet arasında sınırlar ve engelleyici sonuçta pozitif başarısız adet ister. Zorunlu fact alanları ve pozitif ağırlıklı kural sürümüne yabancı anahtar, eksik ölçü ve sıfır ağırlığı engeller. Birincil anahtar aynı koşu ve veri setinde kural kodunun yinelenmesini önler.

Tam entegrasyon paketi aynı izole hedefte 153/153 geçti (832,806 sn, 0 hata, 0 başarısız, 0 atlama, çıkış 0). 181 günlük prova başlatılmadı.

## Çapraz kaynak yayın kapısı · Sektör martı karar kaydı

İki sentetik kaynağın beklenen çekim tarihleri, özgün çalışma ve snapshot kimlikleri, fact yükleri ve kural sonuçları tek karar altında değerlendiriliyor. Zorunlu kurallar her iki kaynakta ayrı aranıyor. Katalog sürümü bunlardan birini tek kaynağa daraltsa da diğer kaynaktaki eksik kanıt kararı bloke ediyor.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde tam paket 155/155 geçti (901,612 sn, çıkış 0, atlama yok). Bu paket son sorgu düzeltmesinden önce başlatıldı. Düzeltmeden sonraki odaklı koşum 2/2 geçti (16,181 sn). dbt 10 görünümü oluşturdu, 87/87 veri testi ve başlangıç kontrolü geçti. Sözleşme doğrulaması 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. CLI ile eksik kaynakta ilk kayıt ve tekrar ayrı doğrulandı (çıkış 2, eklenen satır sırasıyla 1 ve 0). Bu aşamada 181 günlük prova başlatılmadı.

Hydrogen bağımsız incelemeyi yaptı. Kural kapsamı bulgusu sorgu ve regresyon kontrolüyle kapatıldı. Eşzamanlı tekrar PostgreSQL'in varsayılan READ COMMITTED düzeyinde doğrulandı. Opus 429 kota hatası verdi. Neon ve Carbon son inceleme çağrılarında süre sınırı içinde görüş döndürmedi.

## Sektör martının son güvenilir sürümüne yayın bağlantısı

031 migrasyonu `audit.sector_publication_pointer` görünümünü ekledi. Her makro ve sektör kaynak çifti için son karar ile son güvenilir PASS/WARN kararının iki snapshot kimliği aynı satırda okunur. Öncelik iş tarihine verilir. Son karar blokluysa güncellik uyarısı görünür. İlk güvenilir yayına kadar snapshot kimlikleri NULL kalır.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı 2/2 test (16,587 sn) ve tam paket 155/155 test (891,121 sn) geçti, atlama yoktu. Sentetik senaryo PASS → BLOCKED → WARN → BLOCKED geçişlerini, ilk blok durumunu, eski iş tarihini ve farklı kaynak çiftini doğruladı. dbt 87/87 veri testi, 10 görünüm ve başlangıç kontrolü geçti. Sözleşme kontrolü 19 kaynak, 20 eşleme, 10 KPI yolu ve 18 senaryo için geçti. Neon bağımsız SQL incelemesini tamamladı. Son kararın kural kodları ile sunulan sürümün kanıtlarına erişim belgede açıklandı. Bu aşamada 181 günlük prova başlatılmadı.

## Kanal benimseme martı yayın kararı

`decide-channel-publication` işlemin, kanal ve işlem türü kataloglarının, kurların ve müşteri segment geçmişinin seçilen çekimlerini değerlendirir. Banka kaynakları ortak, kur kaynağı ayrı olabilir. Karar, tamamlanmış yükler ve ilgili özgün çalışmanın güncel DQ sonuçlarıyla verilir. REC-003 için işlem snapshot'ının canlı fark görünümü de kontrol edilir. Canlı fark, değerlendirici sonucu korunarak karar kanıtında ayrıca belirtilir. Yeni komut, sektör kapısının değişmez kayıt ve UUID tekrar sözleşmesini paylaşır.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı 3/3 test geçti. CLI eksik yükte önce `RECORDED`, aynı UUID ile `REPLAYED` döndürdü. Her iki karar BLOCKED, çıkış kodu 2 idi. Sözleşme kontrolü geçti. Neon süre sınırına ulaştı. Hydrogen bağımsız incelemeyi tamamladı. Satır çoğalması ve kısmi ham revizyon varsayımları şema kısıtları ve atomik ingestion işlemiyle karşılaştırıldı. Kural kapsamı değerlendiricinin sorumluluğunda belgelendi. 181 günlük prova başlatılmadı.

Tam entegrasyon paketi aynı izole hedefte 156/156 geçti (861,143 sn, çıkış 0, atlama yok). dbt 87/87 veri testi, 10 görünüm ve başlangıç kontrolü geçti.

## Kanal benimseme martının son güvenilir sürümüne yayın bağlantısı

032 migrasyonu `audit.channel_publication_pointer` görünümünü ekledi. Her banka ve kur kaynağı çifti için son karar ile son PASS/WARN kararının beş snapshot kimliği birlikte okunur. Öncelik iş tarihi, karar zamanı ve karar UUID değerine göredir. Son karar BLOCKED olduğunda güvenilir kimlikler korunur ve güncellik uyarısı açılır. İlk blokta güvenilir alanlar NULL olur.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde odaklı 3/3 test (34,107 sn), tam paket 156/156 test (862,531 sn, atlama yok) ve dbt 87/87 veri testi geçti. Sözleşme kontrolü de geçti. Neon bağımsız SQL incelemesini tamamladı. Kaynak ve snapshot bulguları karar yazıcısının doğrulamasıyla, karar kodları tablo kısıtıyla karşılaştırıldı. Bu aşamada 181 günlük prova başlatılmadı.

## Müşteri aktivitesi martı yayın kararı

`decide-customer-activity-publication`, aynı banka kaynağının beş çekimini değerlendirir. İşlem, müşteri, segment geçmişi, hesap ve işlem türü yükleri tamamlanmış olmalıdır. Kapı müşteri yükünü beklenen tarihin son segment snapshot revizyonuna bağlar. Kontroller arasında TRX-007, canlı REC-003 farkı ve değerlendirici tarafından sağlanan FRE-002 ile REC-006 bulunur.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde son düzeltmeden sonra odaklı 4/4 test geçti (47,071 sn). CLI eksik yükte ilk çağrıda `RECORDED`, tekrarda `REPLAYED` döndürdü. İki çağrıda da karar BLOCKED, çıkış kodu 2 idi. Sözleşme kontrolü geçti. Neon süre sınırına ulaştı ve kısmi çıktısındaki segment revizyonu bulgusu regresyonla kapatıldı. Hydrogen son incelemeyi tamamladı. Satır çoğalması varsayımı yük ve staging tablolarının tekillik kısıtlarıyla karşılaştırıldı. 181 günlük prova başlatılmadı.

Tam entegrasyon koşumu son segment revizyonu düzeltmesinden önce başlatıldı ve 157/157 geçti (874,041 sn, çıkış 0, atlama yok). dbt 87/87 veri testi, 10 görünüm ve başlangıç kontrolü geçti. Son SQL ve segment revizyonu regresyonu ayrı odaklı koşumda doğrulandı.

## Müşteri aktivitesi martının son güvenilir sürümüne yayın bağlantısı

033 migrasyonu, banka kaynağı başına son kararı ve son PASS/WARN kararının beş snapshot kimliğini `audit.customer_activity_publication_pointer` görünümünde sunar. Son karar BLOCKED ise güvenilir kimlikler korunur ve güncellik uyarısı açılır. İlk blokta güvenilir alanlar NULL kalır. İş tarihi, karar zamanı ve karar UUID değeri sıralamayı belirler.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde odaklı 4/4 test (48,791 sn), tam paket 157/157 test (879,542 sn, atlama yok) ve dbt 87/87 veri testi geçti. Sözleşme kontrolü geçti. Neon bağımsız SQL incelemesini tamamladı. README, güncellik uyarısının son kararın bloke olduğunu ve güvenilir sürümün varlığının `trusted_decision_id` ile okunacağını açıklar. 181 günlük prova başlatılmadı.

## Kredi portföyü kalitesi martı yayın kararı

`decide-portfolio-publication`, sentetik ay sonu kredi, taksit, ödeme, dağıtım, segment geçmişi ve kur çekimlerini değerlendirir. Taksit, ödeme ve dağıtım aylık kredi fact yükünün kayıtlı girdileriyle, ödeme ve dağıtım ise kendi tamamlanmış fact yük çiftiyle eşleşir. Canlı REC-004 ve REC-005 farkları ayrıca bloke edici kanıttır. FRE-003 ve REC-006 değerlendirme sonuçları özgün çalışma kimlikleriyle sağlanır.

İzole `postgres-test:55432 / banking_dw_test / banking_test` üzerinde son düzeltmeden sonra odaklı 5/5 test geçti (61,502 sn). İlk odaklı koşum sentetik taksit vadesi kullandırım gününe denk geldiği için portföy senaryosunda hata verdi; fixture mevcut sözleşmeye uyarlandı. Sözleşme kontrolü geçti. CLI eksik yükte önce RECORDED, aynı UUID ile REPLAYED döndürdü. İkisinde de karar BLOCKED ve çıkış kodu 2 idi. Neon zaman aşımına uğradı. Hydrogen incelemesinde saptanan ek ödeme mutabakatı kuralı kapsamı düzeltildi ve regresyonla doğrulandı. 181 günlük prova başlatılmadı.

Tam koşum kapsam düzeltmesinden önce başlatıldı ve 158/158 geçti (901,631 sn, çıkış 0, atlama yok). dbt 87/87 veri testi, 10 görünüm ve başlangıç kontrolü geçti. Son SQL ve ek kural regresyonu ayrı odaklı koşumda doğrulandı.

## Kredi portföyü kalitesi martının son güvenilir sürümüne yayın bağlantısı

034 migrasyonu, banka ve kur kaynağı çifti başına son kararı ve son PASS/WARN kararının altı snapshot kimliğini `audit.portfolio_publication_pointer` görünümünde sunar. Son karar BLOCKED olduğunda kimlikler korunur ve güncellik uyarısı açılır. İlk blokta güvenilir alanlar NULL kalır. İş tarihi, karar zamanı ve karar UUID değeri sıralamayı belirler.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde odaklı 5/5 test (59,712 sn), tam paket 158/158 test (885,311 sn, atlama yok) ve dbt 87/87 veri testi geçti. Sözleşme kontrolü geçti. Neon bağımsız SQL incelemesini tamamladı. Bulgular karar yazıcısının ve tablo kısıtlarının garantileriyle karşılaştırıldı. 181 günlük prova başlatılmadı.

## Yönetici KPI martı yayın kararı

`decide-executive-publication`, aynı takvim ay sonuna ait sentetik bakiye ve kredi fact yüklerini, ayrı seçilebilen kur kaynağını, canlı REC-002 ve REC-004 kontrollerini ve kural kanıtlarını değerlendirir. REC-006 kanıtı önceki ay karşılaştırmasını da kapsar. Aynı karar UUID'si ilk sonucu korur.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde tam paket 158/158 ve dbt veri testleri 87/87 geçti. Tam paket, Hydrogen incelemesi sonrası yapılan son iki düzeltmeden önce başlatıldı. Düzeltmelerden sonra odaklı senaryo 1/1 geçti ve mart hedefli ek kural ile eksik yabancı para kur bağlantısı doğrulandı. Neon çağrısı argüman ayrıştırma hatası verdi. Sözleşme kontrolü geçti. CLI eksik yük için ilk çalıştırmada RECORDED, tekrarda REPLAYED ve her ikisinde çıkış kodu 2 döndürdü. 181 günlük prova başlatılmadı.

## Yönetici KPI martının son güvenilir sürümüne yayın bağlantısı

035 migrasyonu, `audit.executive_publication_pointer` görünümünde banka ve kur kaynağı çifti başına son kararı ve son PASS/WARN kararının bakiye, kredi ve kur snapshot kimliklerini sunar. İlk BLOCKED kararında güvenilir alanlar NULL kalır. Daha sonraki bir BLOCKED kararı güncellik uyarısını açar ve önceki güvenilir bağlantıyı korur.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde odaklı regresyon 1/1 ve tam paket 158/158 geçti (896,896 sn, atlama yok). dbt 87/87 veri testi, 10 görünüm ve başlangıç kontrolü geçti. Sözleşme kontrolü geçti. Neon bağımsız SQL incelemesini tamamladı ve bulgular karar yazıcısının sözleşmesi ile tablo kısıtlarına göre değerlendirildi. 181 günlük prova başlatılmadı.

## Şube performansı martı yayın kararı

`decide-branch-publication`, sentetik martın finansal kısmı için ortak ay sonu bakiye ve kredi yüklerini, kuru, şubeyi ve aynı boyut yükünde eşleşen hesap ile hesap–şube geçmişini değerlendirir. Canlı REC-002/004 farklarını ve seçilen şube SCD sürümüyle bağdaşmayan fact anahtarlarını bloke eder. Karar altı snapshot kimliğini ve kural kanıtlarını saklar. Aynı UUID ile tekrar sıfır yeni kayıt üretir.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde son odaklı regresyon 1/1 ve tam entegrasyon paketi 158/158 geçti (951,955 sn, atlama yok). dbt 87/87 veri testi, 10 görünüm ve başlangıç kontrolü geçti. Tam paketin keşfinden sonra eklenen belge eşitleme testleri ayrı koşumda 3/3 geçti. CLI eksik kaynakta RECORDED ve REPLAYED için çıkış kodu 2, tekrarda sıfır ekleme verdi. Sözleşme kontrolü geçti. Neon çağrısı argüman ayrıştırma hatası verdi ve Hydrogen bağımsız SQL incelemesini tamamladı. 181 günlük prova başlatılmadı.

## Şube performansı martının son güvenilir yayını

036 migrasyonu, `audit.branch_publication_pointer` görünümünde banka ve kur kaynağı çifti başına son kararı ve son PASS/WARN kararının bakiye, kredi, kur, şube, hesap ve hesap–şube geçmişi snapshot kimliklerini sunar. İlk BLOCKED kararında güvenilir alanlar NULL kalır. Sonraki BLOCKED kararı güncellik uyarısı verir ve önceki güvenilir bağlantıyı korur. Kararın ayrıntıları `trusted_decision_id` üzerinden izlenebilir.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde odaklı regresyon 1/1 geçti. Tam koşumda 161 testin 160'ı geçti (923,910 sn, 0 atlama). Belge eşitleme testinin sabit migration numarası düzeltildi ve üç belge testi ayrı koşumda 3/3 geçti. Düzeltmeden sonra tam paket yeniden başlatılmadı. dbt 10 görünümü, 87/87 veri testini ve başlangıç kontrolünü tamamladı. Sözleşme kontrolü geçti. Neon bağımsız SQL incelemesinde bulgu bildirmedi. 181 günlük prova başlatılmadı.

## Alan yayını bloke olduğunda KPI-010 görünürlüğü

Sentetik şube performansı regresyonu, yeni şube çekiminin `REF-002` sonucu alan yayınını bloke ettiğinde son güvenilir altı snapshot kimliğinin korunduğunu doğrular. Aynı koşu ve veri seti için `analytics_test.kpi_010_data_quality_score` satırı sorgulanabilir kalır ve `BLOCKED` durumuyla `REF-002` kodunu gösterir. Kapsam veri ambarı görünümüdür.

İzole `postgres-test:55432 / banking_dw_test / banking_test` hedefinde odaklı regresyon 1/1, tam paket 161/161 (898,451 sn, 0 atlama) geçti. dbt 10 görünüm, 87/87 veri testi ve başlangıç kontrolünü tamamladı. Sözleşme ve belge eşitleme kontrolleri geçti. Opus çağrısı argüman ayrıştırma hatası verdi. Neon, gönderilen test kesiti ve SQL görünümünde bulgu bildirmedi. 181 günlük prova başlatılmadı.

## Sonraki çalışmalar

- [x] MAP-018 `fact_fx_rate_daily` günlük kur fact'i
- [x] MAP-001–MAP-006 as-of kur kullanan günlük hesap bakiyesi fact'i
- [x] MAP-008–MAP-011 işlem fact'i ve tarihsel kanal bağlantısı
- [x] MAP-012–MAP-016 ay sonu kredi fact'i
- [x] MAP-017 ve MAP-020 kredi ödeme dağıtımı fact'i
- [x] MAP-019 dış gösterge gözlemi fact'i
- [x] `fact_data_quality_result` kalite sonucu fact'i
- [x] KPI-001 Toplam Mevduat için ilk sentetik golden referans
- [x] KPI-002 Brüt Kredi Bakiyesi için sentetik golden referans
- [x] KPI-003 Kredi/Mevduat Oranı için ortak ay sonu sentetik golden referans
- [x] KPI-004 PAR30 için sentetik golden referans
- [x] KPI-005 NPL oranı için sentetik golden referans
- [x] KPI-006 Aktif Müşteri için sentetik golden referans
- [x] KPI-007 Dijital İşlem Payı için sentetik golden referans
- [x] KPI-008 Aylık Bakiye Büyümesi için sentetik golden referans
- [x] KPI-009 İşlem Adedi ve Tutarı için sentetik golden referans
- [x] KPI-010 Veri Kalite Skoru için sentetik golden referans
- [x] WF-1 provasındaki 15 veri seti dışındaki kaynaklar için uçtan uca doğrulama
- [x] dbt transformations
  - [x] dbt proje temeli ve KPI-001 sentetik aylık mevduat görünümü
  - [x] KPI-002 sentetik aylık brüt kredi bakiyesi görünümü
  - [x] KPI-003 ortak ay sonu sentetik kredi/mevduat oranı görünümü
  - [x] KPI-004 sentetik aylık PAR30 görünümü
  - [x] KPI-005 sentetik aylık NPL görünümü
  - [x] KPI-006 sentetik aktif müşteri görünümü
  - [x] KPI-007 sentetik dijital işlem payı görünümü
  - [x] KPI-008 sentetik aylık bakiye büyümesi görünümü ve süreç başına tek dbt build
  - [x] KPI-009 sentetik işlem adedi ve tutarı görünümü
  - [x] KPI-010 sentetik veri kalite skoru görünümü
- [x] Çapraz kaynak, veri ambarı ve yayın kalite kontrolleri
  - [x] REC-005 tamamlanmış yüklemelerde ödeme → dağıtım fact mutabakatı
  - [x] REC-002 tamamlanmış yüklemelerde günlük bakiye → fact mutabakatı
  - [x] REC-003 tamamlanmış yüklemelerde işlem adedi ve imzalı tutar mutabakatı
  - [x] REC-004 tamamlanmış yüklemelerde ay sonu kredi anaparası mutabakatı
  - [x] REC-006 KPI-001 ay sonu mevduat fact–mart mutabakatı
  - [x] REC-006 KPI-002 ay sonu brüt kredi bakiyesi fact–mart mutabakatı
  - [x] REC-006 KPI-003 ay sonu kredi/mevduat oranı fact–mart mutabakatı
  - [x] REC-006 KPI-004 ay sonu PAR30 fact–mart mutabakatı
  - [x] REC-006 KPI-005 ay sonu NPL fact–mart mutabakatı
  - [x] REC-006 KPI-006 günlük aktif müşteri fact–mart mutabakatı
  - [x] REC-006 KPI-007 günlük dijital işlem payı fact–mart mutabakatı
  - [x] REC-006 KPI-008 aylık bakiye büyümesi fact–mart mutabakatı
  - [x] REC-006 KPI-009 günlük işlem adedi ve tutarı fact–mart mutabakatı
  - [x] REC-006 KPI-010 veri kalite skoru fact–mart mutabakatı
  - [x] Çapraz kaynak yayın kapısı
    - [x] Sentetik sektör martı için makro gösterge ve sektör kıyaslama kaynaklarından değişmez yayın kararı
    - [x] Sektör martının son güvenilir sürümüne yayın bağlantısı
    - [x] Kanal benimseme martı için değişmez yayın kararı
    - [x] Kanal benimseme martının son güvenilir sürümüne yayın bağlantısı
    - [x] Müşteri aktivitesi martı için değişmez yayın kararı
    - [x] Müşteri aktivitesi martının son güvenilir sürümüne yayın bağlantısı
    - [x] Kredi portföyü kalitesi martı için değişmez yayın kararı
    - [x] Kredi portföyü kalitesi martının son güvenilir sürümüne yayın bağlantısı
    - [x] Yönetici KPI martı için değişmez yayın kararı
    - [x] Yönetici KPI martının son güvenilir sürümüne yayın bağlantısı
    - [x] Sentetik şube performansı martının finansal kısmı için değişmez yayın kararı
    - [x] Şube performansı martının son güvenilir sürümüne yayın bağlantısı
    - [x] Alan yayını bloke olduğunda veri kalitesi martındaki koşu ve kural görünürlüğü
  - [x] Power BI KPI-001–KPI-010 için REC-007 SQL/DAX mutabakatı
- [x] Power BI uygulaması
  - [x] Sentetik yönetici yayın durumu için PBIP model ve tablo tanımı
    - Model TOM ile açıldı, beş PBIR şeması ve altı alan bağı doğrulandı. İzole SQL kontrolünde bloke iki kaynak çiftinden biri önceki güvenilir tarihi, diğeri boş tarihi verdi. Tam paket 161/161, dbt 87/87 geçti. Dış inceleme CLI argüman hatasında kaldı.
  - [x] REC-007 yayın durumu için iki sentetik SQL senaryosu ve Desktop DAX sorgusu
    - SQL iki kaynak çiftinde beklenen sonuçları verdi. Tekrar çalıştırmada 0 yeni karar yazıldı. Opus incelemesi sonrası tarih, boş değer ve Boolean karşılaştırma kuralları belgelendi.
  - [x] Desktop canlı yenilemesi, veri satırlarının görsel kontrolü ve REC-007 yayın durumu SQL/DAX eşleşmesi
    - Kullanıcı Desktop yenilemesini ve rapordaki iki sentetik satırı doğruladı. Açık Desktop modelinde `REC-007.dax` çıktısı, izole `postgres-test:55432 / banking_dw_test / banking_test` üzerindeki salt okunur `audit.executive_publication_pointer` sorgusuyla eşleşti (2/2 satır, 12/12 alan). İki karar da `BLOCKED`, karar tarihi `2099-02-28` ve güncellik uyarısı Doğru. `SYN-REC007-FX-FIRST` güvenilir tarih için DAX BLANK ve SQL NULL, `SYN-REC007-FX-PRIOR` ise `2099-01-31` döndürdü.
    - DAX ve model dosyalarında değişiklik gerekmedi. Mevcut Opus incelemesi geçerli. Tam entegrasyon paketi, dbt ve 181 günlük prova bu doğrulama diliminde başlatılmadı.
  - [x] KPI-001 Toplam Mevduat ölçüsü (son güvenilir bakiye snapshot'ı) ve REC-007 SQL/DAX mutabakatı
    - `037_executive_trusted_deposits.sql` güvenilir snapshot'ın kayda aldığı ay sonu bakiye satırlarını kullanır. Önceki fact satırlarını yeniden kullanan revizyonlar hesap, tarih ve para birimi üzerinden çözülür. Eksik eşleşme veya seçilen kur kaynağıyla uyuşmayan dövizli fact bağlantısı tutarı boş bırakır. Rapor tablosu boş tutarlı yayın durumlarını da gösterir.
    - İzole SQL ve yenilenen Power BI Desktop modeli 2/2 satır ve 10/10 alanda eşleşti. İki karar da `BLOCKED`. İlk blokta tutar boş, sonraki blokta 30 Eylül 2025 güvenilir snapshot'ından 125,10 TRY. Desktop görselinde her iki satır görüldü. Çoklu kaynak çifti toplamı DAX BLANK, tekrarda yeni fact ve karar sayıları sıfır. Önceki REC-007 yayın durumu sorgusu 2/2 satırı korudu.
    - Opus model kimliğini CLI kabul etmedi. Neon bağımsız incelemesinin ardından kur kaynağı kontrolü ve birden çok kaynak çiftinde boş toplam doğrulandı. Odaklı PostgreSQL regresyonu, sözleşme kontrolü ve belge eşitleme 3/3 geçti.
    - İzole tam entegrasyon 161/161 geçti (1.017,710 sn, 0 atlama). dbt 10 görünüm, 87/87 veri testi ve başlangıç kontrolünü tamamladı. 181 günlük prova bu dilimde başlatılmadı.
  - [x] Son güvenilir kredi snapshot'ına bağlı KPI-002 Brüt Kredi Bakiyesi ve REC-007 SQL/DAX mutabakatı
    - Migration 038, seçili ay sonu kredi yükünün aktif anaparasını rapora bağladı. İzole SQL ile yenilenen Desktop DAX modeli 2/2 satır ve 10/10 alanda eşleşti. Raporda ilk blokta boş tutar, sonraki blokta 30 Kasım 2025 snapshot'ından 275,25 TRY görüldü. İki kaynak çifti birlikte seçildiğinde DAX toplamı boş kaldı. Tekrarda 0 yeni fact ve 0 yeni karar.
    - Opus incelemesi sonrasında DAX sorgusuna satır ve tekil kur kaynağı sayımları eklendi. Odaklı PostgreSQL regresyonu ve belge eşitleme testleri 4/4 geçti. Kapanışta izole tam entegrasyon 161/161 (0 atlama), dbt 10 görünüm ve 87/87 veri testi, sözleşme denetimi geçti. 181 günlük prova yeniden başlatılmadı.
  - [x] Power BI KPI-003 Kredi/Mevduat Oranı ve REC-007 SQL/DAX mutabakatı
    - Oran, aynı kaynak çifti ve güvenilir ay sonuna ait mevcut mevduat ve kredi ölçülerinden hesaplanır. İzole SQL ve yenilenen Power BI Desktop DAX motoru 6/6 sentetik satır ve 42/42 alanda eşleşti. Altı çift toplamında DAX boş döndü.
    - Rapor, sonraki blokta 30 Kasım 2025 tarihli 275,25 TRY kredi ve 200,00 TRY mevduat için %137,63 gösterdi. İlk blokta, eksik kredide veya mevduatta, uyuşmayan ay sonunda ve sıfır mevduatta oran boş kaldı. Replay 0 yeni fact ve 0 yeni karar üretti.
    - Opus bağımsız incelemesinden sonra uyuşmayan ay sonu senaryosu eklendi ve KPI-002 SQL/DAX regresyonu 2/2 satır ve 10/10 alanda geçti.
    - Sözleşme kontrolü ve belge eşitleme testleri 3/3 geçti. Çevrimdışı koşu veritabanı testlerini atladı. İzole tam entegrasyon 161/161 geçti (0 atlama, 933,394 sn). dbt 10 görünüm oluşturdu, 87/87 veri testi geçti. 181 günlük prova yeniden başlatılmadı.
  - [x] Power BI KPI-004 PAR30 ve REC-007 SQL/DAX mutabakatı
    - Migration 039, PAR30 bakiyesini brüt kredi bakiyesiyle aynı güvenilir ay sonu yükü, satır sayısı ve kur kontrollerine bağladı. İzole SQL ve yenilenen Desktop DAX 3/3 satır ve 21/21 alanda eşleşti. Rapor ilk blokta boş, 31 Ekim 2025 portföyünde %0,00 ve 30 Kasım 2025 portföyünde %25,00 gösterdi.
    - Kasım portföyünde 30 gün geciken kredinin 100,00 TRY kalan anaparası 400,00 TRY brüt bakiye üzerinden hesaplandı. 29 günlük kredi paya dahil edilmedi. Çoklu kaynak çifti toplamında DAX bakiye ve oranı boş bıraktı. Replay 0 yeni fact ve 0 yeni karar üretti. KPI-003 regresyonunda SQL/DAX 6/6 satır ve 42/42 alanda eşleşti.
    - Opus bağımsız incelemesi sonrasında izole regresyon kapsamı 29/30 gün eşiği, sıfır brüt bakiye ve terkin ile genişletildi. Sözleşme kontrolü ve belge eşitleme testleri 3/3 geçti. Çevrimdışı koşu 84 testten geçti ve veritabanı gerektiren 77 testi atladı. İzole tam entegrasyon 161/161 geçti (0 atlama, 933,347 sn). dbt 10 görünüm oluşturdu, 87/87 veri testi geçti. 181 günlük prova yeniden başlatılmadı.

  - [x] Power BI KPI-005 NPL Oranı ve REC-007 SQL/DAX mutabakatı
    - Migration 040 NPL bakiyesini mevcut güvenilir ay sonu kredi yüküne bağladı. Yenilenen Desktop DAX motoru, izole SQL ile 3/3 sentetik satır ve 21/21 alanda eşleşti. İlk blokta oran boş, 31 Ekim 2025 portföyünde %0 ve 30 Kasım 2025 portföyünde %25.
    - Kasım portföyünde 90 gün geciken kredinin 100,00 TRY kalan anaparası 400,00 TRY brüt bakiye üzerinden hesaplandı. 89 gün geciken kredi brüt bakiyeye dahil edildi. Çoklu kaynak çifti toplamında DAX NPL bakiyesi ve oranı boş kaldı. Replay 0 yeni fact ve 0 yeni karar üretti. KPI-004 SQL/DAX regresyonu 3/3 satır ve 21/21 alanda geçti.
    - Opus incelemesinin ardından sentetik vade güvenilir tarihe göre tanımlandı ve fixture tekrar doğrulandı. İzole tam entegrasyon 161/161 (0 atlama, 921,380 sn), dbt 10 görünüm ve 87/87 veri testi, sözleşme denetimi ve 3 belge eşitleme testi geçti. 181 günlük prova yeniden başlatılmadı.

  - [x] Power BI KPI-006 Aktif Müşteri ve REC-007 SQL/DAX mutabakatı
    - Migration 041, banka kaynağı başına güvenilir işlem yükünü geçmişin üst sınırı olarak kullanır. Güvenilir tarih dahil 30 günlük pencerede tekil müşteriler sayılır. Güvenilir pencereye giren ters işlem, bağlı işlemi hesaptan çıkarır.
    - İzole SQL ve yenilenen Power BI Desktop DAX 3/3 satırda ve 18/18 alanda eşleşti. Müşteri aktivitesi sayfasında ilk blok boş, sonraki blokta 1 ve uygun müşteri kalmayan güvenilir pencerede 0 görüldü. Çoklu banka toplamı boş kaldı.
    - Pencere 29 gün önceki işlemleri kapsadı. 30 gün önceki işlem, güvenilir yükten sonra yüklenen aynı gün revizyonu ve güvenilir tarihte ters çevrilmiş işlem sayımı artırmadı. Aynı müşterinin iki işlemi tek müşteri sayıldı. Replay 0 yeni fact ve 0 yeni karar üretti.
    - Opus incelemesindeki zaman damgası ve işlem tekilliği kontrolleri loader ve şema üzerinden teyit edildi. Gerçek yayın kapısı odaklı regresyonu, sözleşme denetimi ve 3 belge eşitleme testi geçti. KPI-005 SQL/DAX regresyonu 3/3 satır ve 21/21 alanda eşleşti.
    - İzole tam entegrasyon 161/161 (0 atlama, 927,364 sn), dbt 10 görünüm ve 87/87 veri testi geçti. 181 günlük prova yeniden başlatılmadı.

  - [x] Power BI KPI-007 Dijital İşlem Oranı ve REC-007 SQL/DAX mutabakatı
    - Migration 042, banka ve kur kaynağı çifti başına güvenilir işlem yükünü üst sınır alır. Ay başından güvenilir tarihe kadar uygun işlemler tarihsel kanal sürümüne göre sayılır. Güvenilir kesimde terslenen orijinaller çıkarılır.
    - İzole SQL ve yenilenen Desktop DAX 4/4 sentetik satır ve 36/36 alanda eşleşti. Kanal benimseme sayfası ilk blokta boş, sonraki blokta 1/2 (%50), yalnızca dijital olmayan işlemde 0/1 (%0) ve sıfır paydada 0/0 (boş oran) gösterdi. Çoklu banka ve tek banka içindeki çoklu kur toplamlarında üç ölçü boş kaldı.
    - Önceki aya ait işlem ve güvenilir yükten sonra gelen aynı gün ters işlemi hesap dışında kaldı. Replay 0 yeni fact ve 0 yeni karar üretti. KPI-006 SQL/DAX regresyonu 3/3 satır ve 18/18 alanla eşleşti.
    - Opus incelemesinde gündeme gelen yük ve karar zaman damgaları, işlem tekilliği ve kanal yabancı anahtarı DDL üzerinden teyit edildi. Odaklı yayın kapısı regresyonları 2/2, sözleşme denetimi ve belge eşitleme testleri 3/3 geçti.
    - İzole tam entegrasyon 161/161 (0 atlama, 937,133 sn), dbt 10 görünüm ve 87/87 veri testi geçti. 181 günlük prova yeniden başlatılmadı.

  - [x] Power BI KPI-008 Aylık Bakiye Büyümesi ve REC-007 SQL/DAX mutabakatı
    - Migration 043, aynı banka ve kur çifti için güvenilir çekim ay sonunu ve hemen önceki takvim ay sonunu eşleştirir. Cari karar kaydedildiğinde bilinen son PASS/WARN önceki dönem için korunur. Yayın kararı ay sonundan sonra verilebilir.
    - Yenilenen Power BI Desktop ile izole SQL 7/7 sentetik satır ve 91/91 alanda eşleşti. Yönetici tablosunda mevduat ve kredi büyümesi ayrı sütunlarda açıldı. Sonraki blokta oranlar %50 ve %25, sıfır cari mevduatta -%100. Önceki bakiye eksik veya sıfırken oran boş kaldı. Çoklu kaynak çifti toplamındaki dört büyüme ve değişim ölçüsü boş. Replay 0 yeni fact ve 0 yeni karar üretti.
    - Opus incelemesinin ardından mevduat fact'inde kayıtlı kur referansla karşılaştırıldı. İzole yayın kapısı testi, gecikmeli karar, gözlenen sıfır kredi bakiyesi ve tutarsız kur davranışını doğruladı. KPI-003 ve KPI-005 Desktop regresyonları, sözleşme denetimi ve 3 belge eşitleme testi geçti.
    - İzole tam entegrasyon 161/161 geçti (0 atlama, 968,420 sn). dbt 10 görünüm oluşturdu ve 87/87 veri testi geçti. 181 günlük prova yeniden başlatılmadı.

  - [x] Power BI KPI-009 İşlem Adedi ve Tutarı ve REC-007 SQL/DAX mutabakatı
    - Migration 044, Kanal Benimseme raporunun güvenilir ay başı–kesim tarihi ve işlem yükü kapsamına brüt TRY tutarını ekler. KPI-009, KPI-007'nin uygun işlem adedini ve ters işlem kesimini kullanır.
    - Yenilenen Desktop DAX ve izole SQL 5/5 sentetik satırda ve 40/40 alanda eşleşti. İlk blokta iki ölçü boş, sonraki blokta 2 işlem ve 20,00 TRY korundu. Kuruşlu örnekte 2 işlem ve 17,28 TRY, uygun işlemi olmayan güvenilir yayında 0 işlem ve 0 TRY görüldü. Çoklu kaynak çifti toplamları boş kaldı. Replay 0 yeni fact ve 0 yeni karar üretti.
    - Opus incelemesinden sonra fact'in satır bazında yuvarlanan `numeric(28,2)` kolonuyla toplama teyit edildi ve kuruşlu Desktop senaryosu eklendi. Power BI tutarı mevcut para alanları gibi `double` türünde iki ondalıkla gösterir.
    - Gerçek yayın kapısı testi iki USD işleminden 3,07 TRY'yi doğruladı. KPI-007 Desktop regresyonu 5/5 satır ve 45/45 alanda eşleşti. Sözleşme ve belge eşitleme kontrolleri geçti.
    - İzole tam entegrasyon 161/161 geçti (0 atlama, 1.021,397 sn). dbt 10 görünüm oluşturdu ve 87/87 veri testi geçti. 181 günlük prova yeniden başlatılmadı.

  - [x] Power BI KPI-010 Veri Kalite Skoru ve REC-007 SQL/DAX mutabakatı
    - Sentetik Veri Kalitesi sayfası, mevcut dbt görünümündeki koşu ve veri seti başına ağırlıklı skoru, kural kararını ve engelleyici kural listesini gösterir. Kaynak sistem, çekim tarihi, revizyon ve koşu kimliği kalite sonucunun kaynağını izlenebilir kılar.
    - Yenilenen Desktop DAX ve izole SQL 5/5 koşuda ve 50/50 alanda eşleşti. İki müşteri koşusu %99,30 skorla sırasıyla BLOCKED ve WARN verdi. Şube koşusunda BLOCKED kararı ve sıralı REC-001, REF-002 kodları görünür kaldı. Değerlendirmesiz koşuda skor ve karar, çoklu koşu toplamlarında skor boştu. Replay 0 yeni kalite fact'i üretti.
    - Odaklı dbt build bir görünüm ve REC-006 dahil 9/9 veri testiyle geçti. Rapor tablosundaki 10 alan bağlantısı semantik modelle eşleşti. Desktop görselinde şube bloğu ve iki engelleyici kural doğrulandı.
    - Opus incelemesinde gündeme gelen tamsayı ağırlıkları, koşu anahtarının tekilliği ve zorunlu veri seti bağı DDL üzerinden teyit edildi. DAX skorunu karşılaştırırken REC-006 ile aynı 10⁻⁶ yüzde puan toleransı uygulandı.
    - İlk izole tam entegrasyon 160/161 sonuçlandı (0 atlama, 952,166 sn). Tek hatalı testin kasıtlı fark üreten 10 alt senaryosu eski görünüm sütunlarını kullanıyordu. Sütunlar güncellendikten sonra odaklı test 1/1 geçti (228,155 sn). dbt iki koşuda da 10 görünüm ve 87/87 veri testiyle geçti. 181 günlük prova yeniden başlatılmadı.

## Power BI · Sentetik Şube Performansı

- Migration `045`, son PASS/WARN kararının altı snapshot bağlantısından banka ve kur kaynağı çifti ile şube bazında ay sonu mevduat ve brüt kredi tutarlarını sunar. Finansal ay sonu çekimden gelir. İlk blok boş, sonraki blok önceki güvenilir yayını güncellik uyarısıyla korur.
- İzole SQL ve yenilenen Power BI Desktop DAX üç satırda 33/33 alanla eşleşti. Görselde SYN-B01 için 125,10 TRY mevduat ve 275,25 TRY kredi, SYN-B02 için 88,40 TRY mevduat ve boş kredi görüldü. İlk blok ve çoklu kur kaynağı toplamları boş kaldı. Replay 0 yeni finansal fact ve 0 yeni karar üretti.
- Opus incelemesinin ardından finansal veri uyarısı eklendi. Kredi fact'inin şube anahtarı kasıtlı değiştirildiğinde kredi tutarı boşaldı, uyarı göründü ve mevduat değerleri korundu. Test değişikliği geri alındı.
- Desktop açılışını engelleyen ölçü adı çakışması şubeye özgü adlarla giderildi. Şube sorgusu denetlenmiş SQL görünümünü doğrudan okuyarak yenilemedeki döngüsel başvuru hatasını giderdi.
- İzole entegrasyon taramasında 151 testten 141'i geçti. 045 sağlama toplamı güncellenirken üç sınıfın kurulumu durdu. Eşzamanlı dbt koşusu ortak test görünümlerinde çakışınca 10 test hata verdi. Güncel migrasyonla üç sınıfın 10 testi ve tek dbt koşusuyla kalan 10 test ayrı tekrar koşularında geçti. Toplam 161 ayrı test doğrulandı. İzole dbt 10 görünüm ve 87/87 veri testiyle geçti. 181 günlük prova bu aşamada yeniden çalıştırılmadı.

## Power BI · Sentetik Kredi Portföyü Kalitesi

- Migration `046`, portföyün son PASS/WARN kararındaki kredi ve kur snapshot'larıyla brüt bakiye, PAR30 ve NPL tutarlarını hesaplar. Rapor son karar tarihini, güvenilir karar tarihini ve portföy ay sonunu ayrı gösterir. Veri uyarısı, güvenilir yükteki uyuşmazlığı belirtir. Uygun aktif kredi bulunmadığında mevcut KPI-002 davranışı korunur ve tutarlar boş kalır.
- İzole SQL ve yenilenen Power BI Desktop DAX 3/3 sentetik satırda 42/42 alanla eşleşti. İlk blokta ölçüler ve güvenilir tarihler boş kaldı. Ekim PASS portföyünde NPL %0, sonraki blokta korunan kasım WARN portföyünde brüt bakiye 400,00 TRY, PAR30 %100 ve NPL %25. Çoklu kaynak çifti toplamında beş ölçü boş kaldı. Replay 0 yeni fact ve 0 yeni karar üretti.
- Gerçek yayın kapısı regresyonu 1/1 geçti. Güvenilir kredi fact satırı geçici olarak kaldırılınca tutarlar boşaldı ve portföy veri uyarısı göründü. Geri alımdan sonra önceki tutarlar korundu. dbt 10 görünüm oluşturdu ve 87/87 veri testi geçti.
- Opus incelemesinden sonra işaretçinin yalnız PASS/WARN kanıtını kullandığı, raporun ham tutar alanlarını gizlediği ve kredi boyut yükünün snapshot başına tekil olduğu kaynak tanımlarından kontrol edildi.
- Son izole tam entegrasyon koşusu 161/161 geçti (0 atlama, 1.024,239 sn). Tam koşudaki dbt build 10 görünüm ve 87/87 veri testiyle geçti. 181 günlük prova bu aşamada yeniden çalıştırılmadı.

## Power BI · Sentetik Sektör Karşılaştırması

- Migration `047`, son PASS/WARN kararındaki makro ve sektör çekimlerini rapora bağlar. Her çekimde gösterge ve gözlem tarihi başına en yüksek revizyonu seçer. Önceki fact yükünden tekrar kullanılan aynı gözlem görünür kalır. Kaynak, çekim tarihi, gözlem tarihi, revizyon ve birim gözlemle birlikte gösterilir.
- İzole SQL ve yenilenen Desktop DAX 3/3 satırda 51/51 alanla eşleşti. İlk blokta gözlemler boştu. Sonraki blokta sentetik makro %5,25 ve sektör %3,75 korundu. Bloke sektör revizyonu %9,75 dışarıda kaldı. Birden fazla gözlemi içeren toplam boştu. Replay 0 yeni fact ve 0 yeni karar üretti.
- Odaklı yayın kapısı testleri 2/2 geçti. Güvenilir sektör fact değeri geçici olarak değiştirildiğinde makro ve sektör gözlemleri boşaldı ve gösterge veri uyarısı göründü. Test değişikliği geri alındı.
- Opus incelemesindeki koşullu bulgular, yük kaydının tekil anahtarı, karşılaştırılan zorunlu alanlar ve yayın kapısının ham satır sayısı kuralı üzerinden kontrol edildi.
- Son izole tam entegrasyon koşusu 161/161 geçti (0 atlama, 1.019,262 sn). dbt 10 görünüm ve 87/87 veri testiyle geçti. 181 günlük prova yeniden çalıştırılmadı.

## Geçmişsiz GitHub teslimi öncesi yerel doğrulama

- Depo dışında hazırlanan 260 dosyalık adayın arşiv girdileri SHA-256 manifestiyle dosya bazında eşleştirildi. Sentetik örnekler ve boş parola şablonu dahil edildi. Git geçmişi, özel çalışma talimatları, `.env`, Power BI önbelleği ve üretilmiş yerel veri aday kapsamı dışında kaldı. README'deki 58 göreli bağlantı adayda çözümlendi.
- Adayda sözleşme ve durum belgesi kontrolleri geçti. Çevrimdışı koşuda 84 test geçti ve 77 veritabanı testi atlandı. Ayrı çalışma kopyası, mevcut Python ve dbt ortamları ile doğrulanmış `postgres-test:55432` hizmetini kullandı. dbt 10 görünüm ve 87/87 veri testiyle, 14 REC-007 hazırlık komutu başarılı tamamlandı.
- Ayrı PBIP kopyası Desktop'ta açılıp yenilendi. 14 DAX sorgusu örnek satır döndürdü. Yönetici yayın durumu ve sektör için izole SQL ile DAX 5/5 satırda 63/63 alanla eşleşti. Sıfırdan kurulum ve yeni tam entegrasyon koşusu yapılmadı. 161/161 sonucu, önceki 047 aşamasının tam koşusuna aittir.
- Opus incelemesi sonrasında zorunlu dosya kontrolü, yerel yol ve kimlik bilgisi kalıpları, dosya hash'leri ve depo dışı doğrulama kontrol edildi. Hedef public depo ve lisans tercihi sonraki aşamada belirlenir.

## Geçmişsiz GitHub portföy snapshot’ı

- MIT lisanslı teslim, doğrulanmış 260 dosyalık adaydan, güncel durum belgelerinden ve `LICENSE` dosyasından oluşur. Power BI sonuçları ve veri örnekleri sentetiktir.
- [Public GitHub snapshot’ı](https://github.com/erolpalaz/banking-data-warehouse-bi-public) anonim Git erişimiyle doğrulandı. `main` dalındaki `224e6f8` tek kök commit’tir. GitHub’daki 261 dosyanın ağaç kimliği yerel teslimle eşleşti. Eski depo private kaldı.
- Yayın kopyasında sözleşme denetimi ve 84 çevrimdışı test geçti. 77 veritabanı testi atlandı. dbt, Power BI Desktop ve 181 günlük prova bu teslim aşamasında yeniden çalıştırılmadı. Gemini Neon yayın envanterine, lisansa ve belge farklarına PASS verdi.

## Public snapshot · Temiz kurulum ve Power BI doğrulaması

- Public `224e6f8` commit’i anonim erişimle ayrı klasöre klonlandı. Proje ve dbt ortamları Python 3.12.13 ile yeniden kuruldu. PostgreSQL 16.13, ayrı Compose projesinin boş volume’ünde `postgres-test:55432`, `banking_dw_test` ve `banking_test` olarak doğrulandı.
- Sözleşme denetimi, tam entegrasyon **161/161** (0 atlama, 892,574 sn), 14 REC-007 hazırlık komutu ve dbt **10 görünüm, 87/87 veri testi** geçti. Python 3.14 ile ilk koşu dbt bağımlılığının başlatma hatası nedeniyle durduruldu. Başarılı koşu Python 3.12 ve yeni test volume’ü kullanır.
- Kullanıcının tamamladığı Desktop yenilemesi sonrası 14 DAX dosyası izole SQL ile **52/52 satır, 486/486 alan** ve **16 toplam denetiminde** eşleşti. Şube Performansı, Kredi Portföyü Kalitesi, Sektör Karşılaştırması ve Veri Kalitesi için sentetik ekran görüntüleri hazırlandı. 181 günlük prova bu aşamada başlatılmadı.
- Kurulum kılavuzuna entegrasyondan önce ayrı dbt ortamı ekleme adımı kondu. Public kök commit doğrulanan referans olarak kullanıldı. Kılavuz ve görseller bu doğrulama sırasında yerelde hazırlandı.

## Public portföy · Kurulum kılavuzu ve Power BI örnekleri

- Belge güncellemesi, kurulum kılavuzunu, eşitlenen durum belgelerini ve dört sentetik Power BI ekran görüntüsünü içerir. Görseller Şube Performansı, Kredi Portföyü Kalitesi, Sektör Karşılaştırması ve Veri Kalitesi sayfalarının rapor alanlarını gösterir.
- Entegrasyon, dbt ve SQL/DAX sonuçları, public kök commit `224e6f8` üzerinde yapılan Windows doğrulamasına aittir. Bu güncellemenin doğrulama kapsamı dosya envanteri, görseller, README bağlantıları ve durum belgeleridir.
- Yayın adayında README’nin 63 göreli yolu ve 3 durum belgesi testi doğrulandı. Dört PNG’de metin veya EXIF bölümü bulunmadı.

## Portföy vakası · Bloke ay sonunda güvenilir kredi/mevduat oranı

- İngilizce README ve Türkçe proje anlatımı, KPI-003 REC-007 senaryosuyla raw, staging, fact, yayın kararı ve Power BI bağlantısını izler. 31 Aralık 2025 blokajında rapor güvenilir 30 Kasım kapanışından %137,63 gösterir. Güvenilir kararın bulunmadığı ilk blokta oran boştur.
- Senaryo karar kayıtlarını doğrudan ekler. Önceki SQL–Desktop mutabakatı, kararların rapora yansıması için referanstır.
- Bu belge diliminde üç durum belgesi testi ve senkronizasyon kontrolü geçti. KPI-003 SQL senaryosu, dbt, Power BI Desktop ve 181 günlük prova yeniden çalıştırılmadı.

## KPI-003 portföy vakası · Geçmişsiz belge yayın adayı

- Geçmişsiz arşiv public `73e772f` tabanından hazırlandı. İngilizce README, Türkçe vaka anlatımı ve iki durum belgesi bu dilimin dört dosyalık farkıdır.
- 265 dosya SHA-256 envanteriyle eşleşti ve 75 göreli bağlantı doğrulandı. Arşivden çıkarılan ağaçta sözleşme ve durum kontrolleri geçti. Çevrimdışı testte 84 test geçti, 77 PostgreSQL testi atlandı. SQL–Desktop, dbt, tam entegrasyon ve 181 günlük prova sonuçları önceki kanıt olarak kalır.

## KPI-003 portföy vakası · Public GitHub yayını

- Dört belge ayrı public klonda commit edildi. [`41b4e84` public main yayını](https://github.com/erolpalaz/banking-data-warehouse-bi-public/commit/41b4e848f4b15da85a92739d5816148d95dce972) anonim klonla doğrulandı. Tek ebeveyn `73e772f`. Uzak ağaçtaki 265 Git dosyası yayın adayı SHA-256 envanteriyle eşleşti.
- Claude Opus yayın ön kontrolüne PASS verdi. Yayın klonunda üç odaklı durum testi, durum senkronizasyonu ve sözleşme denetimi geçti. SQL–Desktop, dbt, tam entegrasyon ve 181 günlük prova bu yayın aşamasında yeniden çalıştırılmadı.

## KPI-003 · Power BI Desktop doğrulaması

- `postgres-test` hizmeti `127.0.0.1:55432`, `banking_dw_test` ve `banking_test` olarak doğrulandı. Mevcut sentetik veri üzerinde iki KPI-003 çalıştırmasının her biri beklenen altı SQL satırını ve 0 yeni fact / 0 yeni karar üretti. dbt 10 görünümü oluşturdu, 87 veri testi geçti.
- Yenilenen Desktop DAX ile izole SQL, REC-007’nin 42 alanında ve ek 12 karar tarihi ve güncellik alanında eşleşti. Üç toplam denetimi geçti. Banka ve kur kaynağı filtrelerinin uygulandığı yerel prova kopyasında tablo yalnızca FIRST ve PRIOR satırlarını gösterdi. İkisi de 31 Aralık 2025 tarihinde `BLOCKED` ve güncellik uyarısı açık. PRIOR 30 Kasım 2025 güvenilir tarihini ve %137,63 oranını gösterdi. FIRST satırında güvenilir tarih ve oran boş kaldı.
- İki yeni Desktop kopyasında ilk yenileme Kanal Benimseme sorgusunda döngüsel başvuru hatası verdi. Aynı dosyada yapılan ikinci yenileme iki kopyada da başarılı oldu. Tam entegrasyon paketi ve 181 günlük prova bu aşamada başlatılmadı.
- Üç durum belgesi testi, senkronizasyon kontrolü ve `git diff --check` geçti.
- Claude Opus, SQL–DAX karşılaştırma koduna, filtreli rapor kanıtına ve prova kapsamına bağımsız incelemede PASS verdi.

## KPI-003 · Teknik belge kapsamı

- Teknik vaka, yeniden üretim bağlantısı ve önceki Desktop doğrulaması proje belgelerinde yer alıyor. Üç durum belgesi testi, durum senkronizasyonu ve `git diff --check` geçti.
- Bu güncelleme, public `41b4e84` tabanına göre üç durum belgesini kapsar. Desktop doğrulama sonuçları önceki koşuya aittir.

## Power BI Desktop · İlk yenileme

- Önbelleksiz PBIP kopyasında ilk yenileme `Sentetik Kanal Benimseme` tablosunda döngüsel başvuru hatası verdi. İkinci yenileme geçti ve KPI-003 izole SQL ile eşleşti. Kanal tablosu aynı `audit.channel_trusted_kpi` görünümünden aynı dokuz kolonu doğrudan sorgulayacak şekilde güncellendi. Değişiklikle iki ayrı temiz kopyada ilk yenileme geçti. Power BI’ın döngüyü hangi iç adımda oluşturduğu doğrulanmadı.
- İki düzeltilmiş kopyada KPI-003 için altı satır, 54 alan ve üç toplam denetimi izole SQL ile eşleşti. İkinci kopyada KPI-007, uygun işlem tutarı dahil beş satır ve 50 alanda eşleşti. İki toplam sonuç kümesi geçti. Claude Opus değişikliğe PASS verdi. Tam PostgreSQL entegrasyonu, dbt ve 181 günlük prova bu aşamada yeniden çalıştırılmadı.

## Sentetik portföy · Kapanış doğrulaması

- Sözleşme denetimi geçti. Çevrimdışı koşuda 84 test geçti, 77 PostgreSQL testi atlandı. Hedef kimliği doğrulanan `postgres-test:55432` üzerinde tam paket 161/161 geçti, atlama yok. Paket içindeki dbt derlemesi 10 görünüm oluşturdu ve 87 veri testi geçti.
- 1 Ocak–30 Haziran 2025 tarihlerini kapsayan 181 günlük WF-1 provası boş bir test volume’ünde geçti. İlk yüklemede 15 sentetik veri kümesinden 1.815 snapshot, 368.369 kabul edilen raw satırı ve 3.756 boyut satırı oluştu. Karantina sıfır. Replay’de 1.815 snapshot `REPLAYED`, yeni raw ve boyut satırı sıfır. Yedi as-of sorgusunda eksik, çoklu ve diğer tutarsız eşleşmeler sıfır. Asıl test servisi yeniden devreye alındı.
- Claude Opus tam test ve prova kanıtına PASS verdi. Power BI Desktop kanıtı önceki temiz kopya denemesinden geliyor. Bu aşama sentetik veriyle yürütüldü. Sırada incelenen dosyalardan son geçmişsiz portföy paketini hazırlamak ve doğrulamak var.

## Completed Week 1 design gate

Day 4 quality design remains valid. Day 5 adds source contracts, source-to-target lineage, synthetic scenario contract and automated reference checks. This is a **design gate only**, not an implemented data warehouse.

1. Every proposed KPI has a source-field or audit-rule result path.
2. The YAML references to source fields, fact measures and quality rules pass structural validation.
3. Financial reconciliation, quarantine and publish-gate behavior are **specified**, not yet demonstrated on data.
4. As-of history and official reference-series selection remain explicit Week 2 risks.
