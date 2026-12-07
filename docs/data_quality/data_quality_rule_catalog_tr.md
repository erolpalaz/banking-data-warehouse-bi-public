# Veri Kalitesi Kural Kataloğu

## Kural standardı

Her kural aşağıdaki metadata'ya sahiptir:

- Sabit kural kimliği
- Hedef veri seti
- Kalite boyutu
- Önem seviyesi
- Test mantığı
- Eşik profili
- Etkilenen veri ürünleri
- Bloklayıcı davranış

Katalogdaki test mantıkları Week 3–5 uygulama aşamasında dbt generic/custom testleri, SQL mutabakat sorguları ve Python kontrollerine dönüştürülecektir.

## 1. Schema ve veri sözleşmesi kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| CON-001 | Tüm gelen veri setleri | Zorunlu kolonların tamamı bulunmalı | Completeness | Critical | zero_failures |
| CON-002 | Tüm gelen veri setleri | Kolon tipleri onaylı sözleşmeyle uyumlu olmalı | Validity | Critical | zero_failures |
| CON-003 | Tüm raw kayıtlar | `source_system`, `source_record_id`, `load_batch_id`, `loaded_at` dolu olmalı | Completeness | High | max_failure_rate_0_1pct |

## 2. Müşteri kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| CUS-001 | `src_customer` | `customer_id` boş olamaz | Completeness | Critical | zero_failures |
| CUS-002 | `src_customer` | Güncel müşteri business key'i tekil olmalı | Uniqueness | Critical | zero_failures |
| CUS-003 | `src_customer` | Müşteri durumu izinli kod listesinden gelmeli | Validity | High | max_failure_rate_0_1pct |
| CUS-004 | `src_customer` | Edinim tarihi gelecekte olamaz ve kapanış tarihini aşamaz | Consistency | High | max_failure_rate_0_1pct |
| CUS-005 | Segment history | Aynı müşteri için aktif segment dönemleri çakışamaz | Consistency | Critical | zero_failures |

## 3. Hesap ve bakiye kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| ACC-001 | `src_account` | `account_id` boş olamaz | Completeness | Critical | zero_failures |
| ACC-002 | `src_account` | Müşteri hesabı geçerli müşteriye bağlanmalı | Referential integrity | Critical | zero_failures |
| ACC-003 | `src_account` | Açılış tarihi kapanış tarihini aşamaz | Consistency | Critical | zero_failures |
| ACC-004 | Daily balance | Hesap + tarih + para birimi grain'i tekil olmalı | Uniqueness | Critical | zero_failures |
| ACC-005 | Daily balance | Bakiye tarihi hesabın açık yaşam döneminde olmalı | Consistency | Critical | zero_failures |
| ACC-006 | Account/balance | Para birimi tanımlı olmalı ve hesap sözleşmesiyle uyumlu olmalı | Validity | Critical | zero_failures |
| ACC-007 | Account branch history | Aynı hesap için servis şubesi dönemleri çakışamaz | Consistency | Critical | zero_failures |
| ACC-008 | `src_account` | Hesap business key'i tekil olmalı | Uniqueness | Critical | zero_failures |

## 4. Kredi ve ödeme kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| LOA-001 | `src_loan` | `loan_id` boş olamaz | Completeness | Critical | zero_failures |
| LOA-002 | `src_loan` | Kredi business key'i tekil olmalı | Uniqueness | Critical | zero_failures |
| LOA-003 | `src_loan` | Kredi geçerli müşteriye bağlanmalı | Referential integrity | Critical | zero_failures |
| LOA-004 | `src_loan` | Kullandırım tarihi vade tarihini aşamaz | Consistency | Critical | zero_failures |
| LOA-005 | Instalment | Kredi + taksit numarası grain'i tekil olmalı | Uniqueness | Critical | zero_failures |
| LOA-006 | Instalment | Planlanan anapara/faiz/ücret negatif olamaz | Validity | Critical | zero_failures |
| LOA-007 | Payment allocation | Ödeme + allocation sequence grain'i tekil olmalı | Uniqueness | Critical | zero_failures |
| LOA-008 | Payment/allocation | Ödeme toplamı dağıtım satırları toplamıyla eşleşmeli | Reconciliation | Critical | money_original |
| LOA-009 | Payment | Ödeme tarihi kullandırım tarihinden önce olamaz | Consistency | Critical | zero_failures |
| LOA-010 | Loan snapshot | Ödenmemiş anapara negatif olamaz | Validity | Critical | zero_failures |
| LOA-011 | Loan snapshot | NPL işaretli kayıtlar PAR30 kümesinin içinde olmalı | Consistency | Critical | zero_failures |

## 5. İşlem kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| TRX-001 | `src_transaction` | `transaction_id` boş olamaz | Completeness | Critical | zero_failures |
| TRX-002 | `src_transaction` | İşlem business key'i tekil olmalı | Uniqueness | Critical | zero_failures |
| TRX-003 | `src_transaction` | İşlem zamanı beklenen pipeline zamanının ilerisinde olamaz | Timeliness | High | max_failure_rate_0_1pct |
| TRX-004 | `src_transaction` | İşlem durumu izinli kod listesinde olmalı | Validity | High | max_failure_rate_0_1pct |
| TRX-005 | `src_transaction` | Brüt tutar negatif olamaz; yön ayrı alanda tutulmalı | Validity | High | max_failure_rate_0_1pct |
| TRX-006 | Customer transaction | Müşteri işlemi geçerli hesaba bağlanmalı | Referential integrity | Critical | zero_failures |
| TRX-007 | Customer transaction | Müşteri tarafından başlatılan işlemde müşteri anahtarı bulunmalı | Completeness | Critical | zero_failures |
| TRX-008 | `src_transaction` | Kanal kodu olay tarihinde geçerli olmalı | Referential integrity | Critical | zero_failures |
| TRX-009 | Reversal | Orijinal işlem bulunmalı; para birimi ve mutlak tutar eşleşmeli | Consistency | Critical | zero_failures |

## 6. Referans ve dış veri kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| REF-001 | Product history | Ürün geçerlilik dönemleri çakışamaz | Consistency | Critical | zero_failures |
| REF-002 | Branch history | Şube geçerlilik dönemleri çakışamaz | Consistency | Critical | zero_failures |
| REF-003 | Channel history | Kanal geçerlilik dönemleri çakışamaz | Consistency | Critical | zero_failures |
| REF-004 | Transaction type history | İşlem türü uygunluk dönemleri çakışamaz | Consistency | Critical | zero_failures |
| REF-005 | FX rate | Tarih + para birimi + kur türü grain'i tekil olmalı | Uniqueness | Critical | zero_failures |
| REF-006 | FX rate | Kur değeri pozitif olmalı | Validity | Critical | zero_failures |
| REF-007 | FX rate | TRY→TRY kuru tam olarak 1 olmalı | Consistency | Critical | rate_precision |
| REF-008 | FX rate | Fallback kur yaşı beş takvim gününü aşmamalı | Timeliness | Critical | zero_failures |
| REF-009 | External indicator | Gösterge, birim, sıklık ve revizyon metadata'sı tutarlı olmalı | Completeness/Validity | High | max_failure_rate_0_1pct |

## 7. Veri ambarı kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| DWH-001 | SCD Type 2 dimensions | Her business key için yalnızca bir güncel satır olmalı | Uniqueness | Critical | zero_failures |
| DWH-002 | SCD Type 2 dimensions | Geçerlilik dönemleri çakışmamalı ve başlangıç < bitiş olmalı | Consistency | Critical | zero_failures |
| DWH-003 | Bütün facts | Onaylı fact grain'i tekil olmalı | Uniqueness | Critical | zero_failures |
| DWH-004 | Bütün facts | Kritik foreign key'ler dimension veya kontrollü özel üyeye bağlanmalı | Referential integrity | Critical | zero_failures |
| DWH-005 | Parasal facts | TRY tutarı kaynak tutar × kullanılan kurla eşleşmeli | Accuracy proxy | Critical | money_try |
| DWH-006 | Loan snapshot | Gecikme bandı, DPD, PAR30 ve NPL bayrakları tutarlı olmalı | Consistency | Critical | zero_failures |
| DWH-007 | Loan mart | Write-off kayıtları aktif brüt kredi paydasına dahil edilmemeli | Consistency | Critical | zero_failures |

## 8. Güncellik kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| FRE-001 | Daily balance | En son bakiye tarihi beklenen T+1 iş tarihini karşılamalı | Timeliness | Critical | expected_business_date |
| FRE-002 | Transactions | İşlem verisi tanımlı günlük cut-off'a kadar gelmiş olmalı | Timeliness | High | expected_business_date |
| FRE-003 | Loan snapshot | Son snapshot en son kapanmış ay sonuna ait olmalı | Timeliness | Critical | latest_closed_month |
| FRE-004 | External data | Gösterge, kaynak yayın takvimine göre güncel olmalı | Timeliness | High | source_schedule |

## 9. Mutabakat kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| REC-001 | Raw → staging | Raw kayıt = accepted + quarantined | Reconciliation | Critical | exact_count |
| REC-002 | Balance source → fact | Tarih/para birimi bakiye toplamı eşleşmeli | Reconciliation | Critical | money_original |
| REC-003 | Transaction source → fact | Adet ve imzalı tutar eşleşmeli | Reconciliation | Critical | exact_count + money_original |
| REC-004 | Loan source → snapshot | Ay sonu brüt anapara toplamı eşleşmeli | Reconciliation | Critical | money_original + money_try |
| REC-005 | Payment → allocation fact | Ödeme ve dağıtım toplamı eşleşmeli | Reconciliation | Critical | money_original |
| REC-006 | Fact → mart | KPI pay, payda, bakiye ve adetleri eşleşmeli | Reconciliation | Critical | ratio_precision/money_try |
| REC-007 | Mart → Power BI | Golden filtre setlerinde DAX ve SQL sonuçları eşleşmeli | Reconciliation | Critical | measure_specific |

## 10. Metadata ve yönetişim kuralları

| ID | Hedef | Kural | Boyut | Seviye | Eşik |
|---|---|---|---|---|---|
| MET-001 | Veri sözlüğü | Yayımlanan analitik alanların iş tanımı bulunmalı | Completeness | Medium | warning_only |
| MET-002 | KPI kataloğu | Her KPI için business owner ve technical owner atanmalı | Completeness | Medium | warning_only |
| MET-003 | Yayımlanan martlar | Kaynak etiketi ve son güvenilir yenilenme zamanı görünür olmalı | Completeness | Medium | warning_only |

## Kural sayıları

| Grup | Kural sayısı |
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
