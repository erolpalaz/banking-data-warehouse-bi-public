# Day 4 Veri Kalitesi Test Senaryoları

Bu senaryolar Day 4 tasarımının kabul testleridir. Uygulama aşamasında sentetik veri üreticisi kontrollü olarak bu hataları enjekte edecek ve beklenen kural/gate davranışı otomatik test edilecektir.

## Hata yakalama senaryoları

| Test | Enjekte edilen durum | Beklenen kural | Beklenen davranış |
|---|---|---|---|
| DQT-001 | `customer_id` boş müşteri | CUS-001 | Kayıt karantinaya alınır; müşteri bağımlı martlar BLOCKED |
| DQT-002 | Aynı güncel `customer_id` iki kez | CUS-002 | Duplicate tespit edilir; dimension yüklemesi durur |
| DQT-003 | Aynı müşteride çakışan segment dönemleri | CUS-005 | SCD üretimi durur; ilgili martlar BLOCKED |
| DQT-004 | Var olmayan müşteriye bağlı hesap | ACC-002 | Hesap karantinaya alınır; sessiz Unknown kullanılmaz |
| DQT-005 | Aynı hesap-gün-para birimi için iki bakiye | ACC-004 | Bakiye fact yüklemesi BLOCKED |
| DQT-006 | Hesap açılmadan önce bakiye | ACC-005 | Kayıt karantinaya alınır |
| DQT-007 | Çakışan hesap-şube dönemleri | ACC-007 | Şube performans martı BLOCKED |
| DQT-008 | Aynı `loan_id` iki kez | LOA-002 | Kredi dimension yüklemesi durur |
| DQT-009 | Aynı kredi-taksit numarası iki kez | LOA-005 | Taksit veri seti BLOCKED |
| DQT-010 | Ödeme toplamı 1.000, dağıtım toplamı 990 | LOA-008/REC-005 | 10 birim fark raporlanır; tahsilat ve kredi martı BLOCKED |
| DQT-011 | Negatif ödenmemiş kredi anaparası | LOA-010 | Snapshot kaydı karantinaya alınır |
| DQT-012 | `is_npl=true`, `is_par30=false` | LOA-011 | Mantık hatası tespit edilir; portföy martı BLOCKED |
| DQT-013 | Yinelenen `transaction_id` | TRX-002 | İşlem fact yüklemesi BLOCKED |
| DQT-014 | Gelecek tarihli işlem | TRX-003 | Kayıt karantinaya alınır; eşik aşılırsa ilgili mart BLOCKED |
| DQT-015 | Müşteri işlemi fakat müşteri anahtarı boş | TRX-007 | Kayıt karantinaya alınır |
| DQT-016 | Reversal var fakat orijinal işlem yok | TRX-009 | Reversal kabul edilmez; işlem martları BLOCKED |
| DQT-017 | USD kuru negatif | REF-006 | TRY kullanan parasal martlar BLOCKED |
| DQT-018 | TRY→TRY kuru 0,99 | REF-007 | Kur tutarsızlığı tespit edilir |
| DQT-019 | Kullanılan fallback kur yedi günlük | REF-008 | İlgili parasal martlar BLOCKED |
| DQT-020 | Aynı müşteri için iki `is_current=true` dimension satırı | DWH-001 | Dimension kalite kapısı başarısız |
| DQT-021 | Fact üzerinde çözümlenmemiş kritik account key | DWH-004 | Fact yayımlanmaz; late-arriving kayıt audit edilir |
| DQT-022 | TRY tutarı kaynak tutar × kurdan farklı | DWH-005 | Fark tolerance ile ölçülür; mart BLOCKED |
| DQT-023 | Raw 1.000, accepted 970, quarantine 20 | REC-001 | Eksik 10 kayıt tespit edilir; domain BLOCKED |
| DQT-024 | Fact kredi toplamı ile mart paydası farklı | REC-006 | KPI martı BLOCKED |
| DQT-025 | SQL sonucu 12,50; Power BI measure 12,70 | REC-007 | Dashboard release BLOCKED |

## Akış ve dayanıklılık senaryoları

| Test | Senaryo | Beklenen sonuç |
|---|---|---|
| DQF-001 | Yalnızca Medium uyarı var | Veri ürünü WARN durumuyla yayımlanır |
| DQF-002 | Genel DQ skoru %99,9 fakat kritik mutabakat hatası var | İlgili veri ürünü BLOCKED |
| DQF-003 | Kredi martı bloklu, işlem martları sağlıklı | İşlem martları yayımlanır; kredi martı son güvenilir snapshot'ta kalır |
| DQF-004 | Bir domain bloklu | `mart_data_quality_run` yine yayımlanır |
| DQF-005 | Karantina kaydı kaynakta düzeltildi | Bütün ilgili kurallar tekrar çalışır; başarılıysa CLOSED |
| DQF-006 | Aynı reprocess iki kez çalıştırıldı | Fact/dimension satırı çoğalmaz |
| DQF-007 | Late-arriving dimension daha sonra geldi | `0` key'li fact audit edilerek doğru key'e bağlanır |
| DQF-008 | Kritik finansal mutabakat için normal waiver talebi | Waiver reddedilir; BLOCKED devam eder |
| DQF-009 | Yeni run başarılı oldu | Önceki başarısız run silinmez; yeni audit sonucu aktif karar olur |
| DQF-010 | Pipeline beklenen tarihte veri almamış | Freshness gate ilgili martı BLOCKED/WARN yapar |

## Tespit performansı kabulü

Sentetik veriye bilerek enjekte edilen ve kataloğun kapsadığı hatalar için:

- Kritik hata tespit recall hedefi: %100
- Bütün enjekte edilmiş hata türlerinde tespit recall hedefi: en az %95
- Kritik hata false negative sayısı: 0
- Kural kimliği olmadan karantina kaydı: 0
- Mutabakat dışı kayıp kayıt: 0

Bu hedef gerçek dünyadaki tüm veri sorunlarını yakalama iddiası değildir; tanımlı ve kontrollü fault-injection setinin kabul kriteridir.
