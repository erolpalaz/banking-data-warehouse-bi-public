# Hafta 1 / Gün 4 Tamamlama Raporu

## Günün hedefi

Veri ambarına giren ve Power BI'a yayımlanan verilerin güvenilirliğini; kural, mutabakat, karantina, yeniden işleme ve yayın kararı düzeyinde tasarlamak.

## Yapılan çalışmalar

### 1. Sekiz kalite boyutu tanımlandı

Completeness, uniqueness, validity, consistency, referential integrity, timeliness, reconciliation ve accuracy proxy boyutları bankacılık örnekleriyle tanımlandı.

### 2. Önem ve eşik sistemi oluşturuldu

- Critical: varsayılan olarak ilgili veri ürününü bloklar.
- High: tolerans aşılırsa bloklar, aksi halde uyarı üretir.
- Medium: bilgi/iyileştirme uyarısıdır.

Finansal ve oran kontrolleri için açık tolerans profilleri belirlendi. Erken yuvarlama yasaklandı.

### 3. DQ skoru ve hard-gate ayrıldı

Ağırlıklı DQ skoru tanımlandı; fakat kritik hata, schema failure, finansal mutabakat veya freshness failure durumunda skorun yayın kararını geçersiz kılamayacağı kaydedildi.

### 4. Altmış altı atomik kural kataloglandı

| Grup | Sayı |
|---|---:|
| Schema/contract | 3 |
| Customer | 5 |
| Account/balance | 8 |
| Loan/payment | 11 |
| Transaction | 9 |
| Reference/external | 9 |
| Warehouse | 7 |
| Freshness | 4 |
| Reconciliation | 7 |
| Metadata/governance | 3 |
| **Toplam** | **66** |

Her kuralın kimliği, hedefi, boyutu, severity değeri, threshold profili ve etkilediği mart tanımlandı.

### 5. Finansal mutabakat çerçevesi kuruldu

- Raw = accepted + quarantine kayıt denklemi
- Bakiye ve işlem kaynak/fact toplamları
- Ödeme olayı ve allocation toplamı
- Kredi ay sonu roll-forward
- Fact ve mart KPI pay/payda mutabakatı
- SQL ve Power BI DAX golden-set doğrulaması

### 6. Karantina ve yeniden işleme tasarlandı

Raw veri değişmeden korunacak. Başarısız kayıt, rule code ve kaynak referansıyla karantinaya alınacak. OPEN → TRIAGED → FIXED/WAIVED → REPROCESSED → CLOSED yaşam döngüsü ve idempotent tekrar işleme kuralları belirlendi.

### 7. Domain bazlı publish gate oluşturuldu

Bir domain'deki hata bütün platformu gereksiz yere durdurmayacak. Bununla birlikte kritik hata yalnızca yüksek DQ skoru nedeniyle yayımlanamayacak. DQ martı diğer martlar bloklu olsa bile güncellenecek.

### 8. Otuz beş test senaryosu oluşturuldu

- 25 hata enjeksiyon senaryosu
- 10 akış/dayanıklılık senaryosu

Kritik enjekte edilmiş hatalar için %100 recall ve sıfır false negative hedefi tanımlandı.

### 9. Makine-okunabilir DQ sözleşmesi oluşturuldu

Kural kataloğu `metadata/data_quality_rules.yml` dosyasına aktarıldı. Bu dosya uygulama aşamasında dbt/SQL/Python kontrollerinin dokümantasyonla uyumunu doğrulayacaktır.

## Neden bu yaklaşım seçildi?

Bankacılık dashboardunda en tehlikeli hata, raporun hiç açılmaması değil; açılıp güvenilir görünmesine rağmen yanlış bakiye veya oran göstermesidir. Bu nedenle yalnızca null/duplicate kontrolleri yeterli görülmemiş; parasal mutabakat, tarihsel dimension bütünlüğü ve domain bazlı yayın kapısı birlikte tasarlanmıştır.

## Bilerek henüz yapılmayanlar

- dbt test kodları
- SQL reconciliation sorguları
- Python karantina/reprocess modülleri
- Gerçek fault-injection veri üretimi
- Power BI DQ dashboardu

Bu parçalar veri üretimi ve pipeline uygulama haftalarında, onaylı kural kimlikleri kullanılarak geliştirilecektir.

## Day 4 kabul kriterleri

| Kriter | Durum | Kanıt |
|---|---|---|
| Kalite boyutları ve severity standardı açık | Geçti | DQ framework |
| Her kritik domain için kural bulunuyor | Geçti | 66 atomik kural |
| Parasal ve kayıt mutabakatı tanımlı | Geçti | Reconciliation framework |
| Karantina/reprocess audit edilebilir | Geçti | Karantina yaşam döngüsü |
| Kritik hata skordan bağımsız blokluyor | Geçti | Publish decision algoritması |
| Domain bazlı yayın davranışı tanımlı | Geçti | Mart bağımlılık matrisi |
| Hata ve akış testleri belirli | Geçti | 35 test senaryosu |
| Kurallar makine tarafından okunabilir | Geçti | YAML DQ sözleşmesi |

## Sonuç

**Hafta 1 / Gün 4 tamamlanmıştır.** Sıradaki aşama Hafta 1 / Gün 5 source-to-target mapping, sentetik veri senaryo sözleşmesi, haftalık mimari kapanış ve iki dilli proje anlatımıdır.
