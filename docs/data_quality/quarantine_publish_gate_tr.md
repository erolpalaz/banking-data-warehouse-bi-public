# Karantina, Yeniden İşleme ve Yayımlama Kapısı

## 1. Karantina amacı

### Uygulama durumu · Hafta 2, Gün 4

`stage --snapshot-id` tamamlanmış bir raw revizyonunu işler. Karantinadaki kayıt, `snapshot_id` ve `record_no` ile ham satıra bağlanır. `audit.quarantine_inventory` bu bağlantıdan kaynak, çekim tarihi, yükleme kimliği ve payload hash'ini gösterir. Hata satırına birden fazla kural kodu yazılabilir. Yeni kayıtlar `OPEN` durumundadır.

Kaynak sözleşmesindeki beklenen kolonlar (nullable alanlar dahil), zorunluluk, tip, enum ve snapshot içi iş anahtarı denetlenir. Para ve kur değerleri fazla ondalık basamak içerirse karantinaya gider. Çakışan dönemlerin ve yinelenen iş anahtarlarının tüm tarafları işaretlenir. Aynı güne bitiş ve başlangıç gelmesi yarı açık dönemlerde geçerlidir. İşlem zamanı kontrolü çekim gününün İstanbul kapanışını esas alır. Kaynakta bilinen gelecekteki kredi vadesi geçerlidir.

`CON-001` eksik/zorunlu alanı, `CON-002` tip veya kolon uyumsuzluğunu belirtir. Kaynağa özel katalog kuralı bulunan yerde onun kodu da saklanır (örneğin `CUS-002`, `ACC-004`, `TRX-005`). Katalogda özel karşılığı bulunmayan yinelenen iş anahtarı ve enum hataları yerel `STG-GRAIN` ve `STG-ENUM` kodlarını alır.

Mutabakat yazılan tablolardan hesaplanır. Her ham satırın iki hedeften tam birinde bulunduğu ve toplamın `raw.snapshot.row_count` ile eşleştiği doğrulanır. `REC-001` başarısızsa kabul, karantina ve tamamlanma kaydı birlikte geri alınır. Aynı snapshot için eşzamanlı çağrılar sıralanır. Yeni kaynak revizyonu kendi sonucunu alır, eski karantina kaydı korunur.

Bu adım tek bir snapshot içindeki kuralları uygular. Kaynaklar arası ödeme ve referans denetimleri sentetik fixture doğrulayıcılarında ayrıca çalışır. Sektör martı için çalışan karar kapısı Bölüm 7'de açıklanmıştır. Operatör çözüm/waiver akışı, kaynaklar arası staging kararları ve diğer martların yayın kapıları tasarım kapsamındadır.

Karantina, hatalı kaydı kaybetmeden analitik katmana ulaşmasını engeller. Raw kayıt değişmeden kalır; karantina tablosu payload'ın güvenli referansını, hata kurallarını ve çözüm durumunu saklar.

## 2. Karantina kayıt yapısı

| Alan | Açıklama |
|---|---|
| `quarantine_id` | Teknik kayıt kimliği |
| `pipeline_run_id` | Hatanın görüldüğü çalışma |
| `source_system` / `source_dataset` | Kaynak konumu |
| `source_record_id` | Business/source key |
| `failed_rule_codes` | Başarısız kural kimlikleri |
| `highest_severity` | En yüksek önem seviyesi |
| `payload_hash` | Değişiklik karşılaştırma hash'i |
| `payload_reference` | Güvenli raw kayıt referansı |
| `status` | OPEN, TRIAGED, FIXED_SOURCE, WAIVED, REPROCESSED, CLOSED |
| `owner` | Veri sahibi/teknik sorumlu |
| `resolution_note` | Düzeltme veya istisna gerekçesi |
| `created_at` / `resolved_at` | Audit zamanları |

Tam raw payload gereksiz yere kopyalanmaz. Bu projede gerçek PII kullanılmasa bile veri minimizasyonu standardı korunur.

## 3. Yaşam döngüsü

```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> TRIAGED
    TRIAGED --> FIXED_SOURCE
    TRIAGED --> WAIVED
    FIXED_SOURCE --> REPROCESSED
    WAIVED --> REPROCESSED
    REPROCESSED --> CLOSED: all blocking rules pass
    REPROCESSED --> TRIAGED: failure remains
```

## 4. Yeniden işleme kuralları

- Reprocess aynı raw kayda ve önceki karantina kimliğine referans verir.
- Aynı düzeltme iki kez çalıştırıldığında fact/dimension kaydı çoğalmaz.
- Düzeltme, yalnızca başarısız kuralı değil bütün ilgili kuralları yeniden çalıştırır.
- Başarılı reprocess eski hata kaydını silmez; durumunu CLOSED yapar.
- Critical finansal mutabakat hatası normal waiver ile kapatılamaz.

## 5. Domain bazlı yayımlama kapısı

Tamamlanmış ödeme dağıtımı yüklemelerinde `audit.payment_allocation_discrepancy`, REC-005 için ödeme snapshot'ını ve aynı yüklemenin dağıtım snapshot'ını fact satırlarıyla karşılaştırır. Ödeme ve para birimi başına dağıtım adedi farklıysa, taraflardan biri eksikse veya özgün para birimindeki mutlak toplam farkı 0,01'i aşarsa görünüm ayrıntı satırı döndürür. dbt testinde her ayrıntı satırı hatadır. Beklenen yüklemenin zamanında tamamlanıp tamamlanmadığı ayrı bir güncellik kontrolü gerektirir.

| Veri ürünü | Kritik bağımlılıklar |
|---|---|
| `mart_executive_kpi_monthly` | Bakiye, kredi snapshot, FX, fact-to-mart mutabakat |
| `mart_portfolio_quality_monthly` | Kredi grain, ödeme dağıtımı, DPD/bucket, NPL/PAR mantığı |
| `mart_customer_activity_monthly` | İşlem grain, müşteri/hesap FK, uygun işlem türü |
| `mart_channel_adoption_monthly` | İşlem, kanal tarihçesi, işlem türü uygunluğu |
| `mart_branch_performance_monthly` | Bakiye/kredi mutabakatı ve şube SCD bütünlüğü |
| `mart_sector_context_monthly` | Dış gösterge metadata, sıklık ve revizyon |
| `mart_data_quality_run` | Pipeline audit tabloları; diğer martlar bloklu olsa da yayımlanır |

KPI-010, `fact_data_quality_result` tablosundaki sonuçları koşu ve veri seti bazında gösterir. Bir kalite kuralı hem alan martının yayımlanmasını engellediğinde hem de ilgili koşunun kalite fact'ine yazıldığında, KPI-010 satırı sorgulanabilir kalır ve engelleyici kuralı listeler. Eksik yükleme veya kapının canlı mutabakatı gibi yalnız karar kanıtına yazılan nedenler `audit.publish_decision` üzerinden izlenir.

## 6. Karar algoritması

```mermaid
flowchart TD
    A["Evaluate product dependencies"] --> B{"Critical failure?"}
    B -- Yes --> X["BLOCKED"]
    B -- No --> C{"Reconciliation or freshness failed?"}
    C -- Yes --> X
    C -- No --> D{"High failure above threshold?"}
    D -- Yes --> X
    D -- No --> E{"Medium or tolerated high warning?"}
    E -- Yes --> W["WARN and publish"]
    E -- No --> P["PASS and publish"]
```

## 7. Publish decision alanları

### Sektör bağlamı için çalışan karar kapısı

`decide-sector-publication` sentetik `mart_sector_context_monthly` için karar üretir. Operatör, `--as-of` ile kararın iş tarihini, `--macro-source` ve `--sector-source` ile kaynak kimliklerini, `--macro-date` ve `--sector-date` ile kaynak takvimlerinde o karar için beklenen çekim tarihlerini verir. Bu tarihler için sorumluluk çağırandadır. Komut takvimi tahmin etmez. İzole test hedefi için `--test-db` kullanılır.

Her iki kaynak için tamamlanmış, en güncel ham revizyonun özgün çalışma kimliği ve sıfırdan fazla satırı kapsayan fact yükleme kaydı aranır. Beklenen bir sonraki revizyon henüz çalışıyorsa veya başarısızsa kapı kapanır. Karar, tek bir PostgreSQL sorgusunun gördüğü kaynak ve kalite kayıtlarına dayanır. Gerekli kontroller CON-001–003, DWH-001–004, REC-001, REC-006, REF-009 ve FRE-004 ile ürün ve ilgili ortak hedefler için katalogda yayımlanan ek kurallardır. Her sonuç özgün çalışmaya ve son kural sürümüne ait olmalı, kararın iş tarihine kadar değerlendirilmiş olmalıdır. REC-006 ve FRE-004 dahil bu değerlendirici sonuçları `load-data-quality-results` ile sağlanır.

Eksik yükleme, eksik değerlendirme, bloke edici hata ve herhangi bir mutabakat veya güncellik hatası `BLOCKED` üretir. Diğer tolerans içi hatalar `WARN`, temiz kanıt `PASS` üretir. Skor yalnızca değerlendirilen sonuçların ağırlıklı oranıdır. Her karar `audit.publish_decision` içinde kaynak, tarih, snapshot, çalışma, revizyon ve kural bazlı kanıtıyla saklanır. Aynı `--decision-id` ve aynı istek ilk kararı döndürür. Yeni kanıtı değerlendirmek için yeni bir UUID gerekir. Çıkış kodu PASS/WARN için 0, BLOCKED için 2, işlem hatasında 1'dir.

031 migrasyonuyla `audit.sector_publication_pointer`, her makro ve sektör kaynak çifti için son kararı ve son PASS/WARN kararının iki snapshot kimliğini birlikte sunar. Öncelik iş tarihi, karar zamanı ve eşitlikte karar UUID değeri sırasındadır. Son karar BLOCKED ise `freshness_warning` doğrudur. İlk güvenilir yayın öncesinde güvenilir karar ve snapshot alanları NULL olur. Hiç karar alınmamış bir kaynak çifti için satır yoktur.

Görünümdeki `blocking_rule_codes` ve `warning_rule_codes` son kararın gerekçeleridir. Sunulan sürümün uyarılarını ve kanıtlarını incelemek için `trusted_decision_id` ile `audit.publish_decision` kaydı okunur.

Kararı `decision_id` tanımlar. `data_product_code` ve `as_of_date` kararın ürününü ve iş tarihini, `request` ise iki kaynak için istenen kimlik ve çekim tarihlerini içerir. Her kaynağın özgün çalışma kimliği `evidence` içinde ayrı tutulur.

`decision` genel sonucu, `blocking_rule_codes` ve `warning_rule_codes` gerekçeleri gösterir. Mutabakat ve güncellik sonuçları `reconciliation_status` ve `freshness_status` alanlarında, ağırlıklı skor `dq_score` alanında, kayıt zamanı ise `decided_at` alanında saklanır.

### Kanal benimseme martı için karar kapısı

`decide-channel-publication`, sentetik `mart_channel_adoption_monthly` için işlemleri, kanal ve işlem türü kataloglarını, kurları ve müşteri segment geçmişini birlikte değerlendirir. Çağıran, her bağımlılık için yayın kapsamına uygun kaynak ve beklenen çekim tarihini verir. Kapı tamamlanmış yükü ve özgün çalışma kimliğine bağlı güncel kural sonuçlarını arar. İşlem için TRX kuralları, FRE-002 ve REC-003/006, bağımlılıklar için ilgili REF kuralları ve CUS-005 ayrı değerlendirilir. REC-003 ayrıca seçilen işlem snapshot’ında `audit.transaction_discrepancy` üzerinden denetlenir.

İşlem, kanal, işlem türü ve segment geçmişi aynı banka kaynağını kullanır. Kur kaynağı ayrı olabilir. FRE-002 ve REC-006 dahil sonuçları `load-data-quality-results` ile sağlayan değerlendirici, her kuralın kapsadığı kayıtları belirler. Karar kodları, tekrar davranışı ve audit kaydı sektör kapısıyla aynı sözleşmeyi kullanır.

032 migrasyonu ile `audit.channel_publication_pointer` görünümü her banka ve kur kaynağı çifti için son kararı ve son PASS/WARN kararının beş snapshot kimliğini gösterir. Sıralama iş tarihi, karar zamanı ve karar UUID değerine göredir. BLOCKED kararı güncellik uyarısını açar. İlk güvenilir yayına kadar snapshot kimlikleri NULL olur. Son kararın kural kodları görünümde, sunulan sürümün kanıtları ise `trusted_decision_id` ile erişilen karar kaydındadır.

### Müşteri aktivitesi martı için karar kapısı

`decide-customer-activity-publication`, sentetik `mart_customer_activity_monthly` için işlem, müşteri, müşteri segment geçmişi, hesap ve işlem türü çekimlerini değerlendirir. Çağıran tek banka kaynağı ve her bağımlılık için beklenen çekim tarihini verir. Müşteri boyutu yükünün, seçilen tarihteki son segment snapshot revizyonunu kullanması gerekir.

Kapı tamamlanmış yükleri ve özgün çalışma kimliklerine bağlı son kural sürümlerinin kanıtlarını arar. İşlem kontrollerine TRX-007, FRE-002 ve REC-003/006, diğer bağımlılıklara müşteri, hesap ve işlem türü kontrolleri dahildir. Canlı REC-003 farkı ayrıca denetlenir. Değerlendirici sonuçları `load-data-quality-results` ile sağlanır. Karar kaydı, tekrar davranışı ve çıkış kodları sektör kapısıyla aynı sözleşmeyi kullanır.

033 migrasyonuyla `audit.customer_activity_publication_pointer` görünümü banka kaynağı başına son kararı ve son PASS/WARN kararının beş snapshot kimliğini gösterir. Öncelik iş tarihi, karar zamanı ve karar UUID değerine göredir. Son karar BLOCKED ise güncellik uyarısı açılır ve güvenilir snapshot kimlikleri korunur. İlk güvenilir yayına kadar bu alanlar NULL olur. Sunulan sürümün karar kanıtı `trusted_decision_id` ile okunur.

### Kredi portföyü kalitesi martı için karar kapısı

`decide-portfolio-publication`, sentetik `mart_portfolio_quality_monthly` için ay sonu kredi, taksit, ödeme, dağıtım, müşteri segment geçmişi ve kur çekimlerini değerlendirir. Çağıran, yayın kapsamına uygun tarihleri ve banka ile kur kaynaklarını verir. Seçilen taksit, ödeme ve dağıtım snapshot’ları aylık kredi fact yükünün girdileri arasında bulunmalıdır. Ödeme ve dağıtım aynı tamamlanmış dağıtım fact yüküne ait olmalıdır.

Kapı, seçilen kredi ve dağıtım snapshot’ları için canlı REC-004 ve REC-005 farklarını ayrı kanıt olarak kaydeder. FRE-003, REC-006 ve diğer gerekli değerlendirme sonuçları `load-data-quality-results` ile sağlanır. Taksit, ödeme ve dağıtım çekimleri tamamlanmış sıfır satırlı yükler olabilir. Bu durumda kapı da tamamlanmış yük kaydını ve değerlendiricinin uygulanan kontroller için kanıtını arar. Karar kaydı, tekrar davranışı ve çıkış kodları sektör kapısıyla aynı sözleşmeyi kullanır.

034 migrasyonuyla `audit.portfolio_publication_pointer`, her banka ve kur kaynağı çifti için son kararı ve son PASS/WARN kararının altı snapshot kimliğini gösterir. Sürüm seçiminde iş tarihi, karar zamanı ve karar UUID değeri sırasıyla kullanılır. Son karar BLOCKED ise güncellik uyarısı açılır. İlk güvenilir yayına kadar güvenilir alanlar NULL kalır. Sunulan sürümün karar kanıtına `trusted_decision_id` ile erişilir.

### Yönetici KPI martı için karar kapısı

`decide-executive-publication`, sentetik `mart_executive_kpi_monthly` için ortak takvim ay sonuna ait günlük bakiye ve kredi çekimlerini aynı banka kaynağından değerlendirir. Kur kaynağı ve ay sonuna kadar beklenen kur çekim tarihi ayrı verilir. Seçilen finansal fact yüklerinde kullanılan yabancı para kurlarının bu kaynaktan gelmesi ve beklenen çekim tarihine kadar alınmış olması gerekir.

Kapı canlı REC-002 ve REC-004 farklarını seçilen snapshot'lar üzerinden kontrol eder. FRE-001, FRE-003 ve REC-006 dahil kural kanıtlarını `load-data-quality-results` ile sağlamak değerlendiricinin sorumluluğundadır. REC-006 kanıtı, büyüme oranının önceki ay karşılaştırması dahil ilgili KPI kapsamını içermelidir. Karar kaydı, tekrar davranışı ve çıkış kodları sektör kapısıyla aynı sözleşmeyi kullanır.

035 migrasyonuyla `audit.executive_publication_pointer`, banka ve kur kaynağı çifti başına son kararı ve son PASS/WARN kararının bakiye, kredi ve kur snapshot kimliklerini gösterir. Kararlar iş tarihi, karar zamanı ve karar UUID değerine göre sıralanır. Son karar BLOCKED ise güncellik uyarısı açılır ve önceki güvenilir bağlantı korunur. İlk güvenilir karara kadar güvenilir alanlar NULL kalır. Kararın kanıtına `trusted_decision_id` ile erişilir.

### Şube performansı martı için karar kapısı

`decide-branch-publication`, sentetik `mart_branch_performance_monthly` için aynı takvim ay sonunun bakiye ve kredi fact yüklerini, şube kataloğunu, hesap ile hesap–şube geçmişi yük çiftini ve kuru değerlendirir. Çağıran, banka ve kur kaynaklarıyla birlikte altı beklenen çekim tarihini verir. Hesap ile hesap–şube geçmişi aynı çekim tarihinden ve aynı tamamlanmış boyut yükünden gelmelidir. Şube, hesap ve kur çekimleri ay sonuna kadar seçilebilir. Canlı REC-002 ve REC-004 mutabakatları ile yabancı para kur kaynağı kontrolü yönetici KPI kapısıyla ortak çalışır.

Bakiye fact'indeki şube, seçilen hesap–şube geçmişindeki atamayla eşleşmelidir. Kredi fact'indeki şube, kaynak kredi kaydındaki şubeyle eşleşmelidir. Her iki durumda fact'in şube anahtarı, seçilen şube kataloğunda kodu, başlangıç tarihi ve bölgesi eşleşen, ay sonunda geçerli bir SCD sürümüne bağlanmalıdır. Sonraki bir çekim bu SCD sürümünü ay sonundan ileri bir tarihte kapatabilir. Atama veya SCD eşleşmesi yoksa kapı `REF-002` ile BLOCKED üretir. Diğer kalite sonuçları, REC-006 dahil, `load-data-quality-results` ile sağlanır. Karar, altı snapshot kimliğini ve kural kanıtlarını `audit.publish_decision` içinde saklar. Aynı UUID ilk kararı döndürür. Bu dilim martın finansal kısmını ve şube bağlantılarını kapsar.

`audit.branch_publication_pointer` görünümü banka ve kur kaynağı çifti başına son kararı ve son PASS/WARN kararının bakiye, kredi, kur, şube, hesap ve hesap–şube geçmişi snapshot kimliklerini gösterir. Kararlar iş tarihi, karar zamanı ve karar UUID değerine göre sıralanır. Son karar BLOCKED ise güncellik uyarısı açılır ve önceki güvenilir bağlantı korunur. İlk güvenilir karara kadar güvenilir alanlar NULL kalır. Kararın kanıtına `trusted_decision_id` ile erişilir.

## 8. Örnek

Bir ay sonunda toplam DQ skoru %99,8 olabilir. Ancak `REC-004` kredi anapara mutabakatı başarısızsa:

- Kredi portföyü ve yönetici KPI martları BLOCKED olur.
- İşlem ve kanal martları kendi kontrolleri geçtiyse yayımlanabilir.
- DQ martı başarısızlığı göstermek için yayımlanır.
- Power BI son güvenilir kredi snapshot'ını göstermeye devam eder ve veri güncellik uyarısı taşır.

Bu davranış, tek bir hatanın bütün platformu gereksiz yere durdurmasını ve kritik bir hatanın yüksek genel skor altında gizlenmesini aynı anda önler.
