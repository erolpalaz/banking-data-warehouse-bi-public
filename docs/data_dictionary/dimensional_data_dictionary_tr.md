# Boyutsal Veri Sözlüğü

## 1. İsimlendirme standardı

- Dimension tabloları `dim_` ile başlar.
- Atomic veya snapshot fact tabloları `fact_` ile başlar.
- Power BI veri ürünleri `mart_` ile başlar.
- Surrogate primary key alanları `<entity>_key` biçimindedir.
- Kaynak business key alanları `<entity>_id` veya `<entity>_code` biçimindedir.
- Tarih foreign key'leri olayın rolünü belirtir: `transaction_date_key`, `snapshot_date_key` gibi.
- Boolean alanlar `is_` veya ölçüm kullanımında `_flag` ile başlar/biter.
- Kaynak para birimi tutarları `_original`, TRY eşdeğerleri `_try` ile biter.

## 2. Bütün dimension'larda ortak teknik alanlar

| Alan | Mantıksal tip | Açıklama |
|---|---|---|
| `<entity>_key` | integer/bigint | Veri ambarı surrogate primary key |
| `source_system` | text | Kaynak sistem kodu |
| `load_batch_id` | text | Kaydı oluşturan yükleme kimliği |
| `loaded_at` | timestamp | Veri ambarına ilk yükleme zamanı |
| `updated_at` | timestamp | Son teknik güncelleme zamanı |
| `record_hash` | text | İzlenen attribute'ların değişiklik hash'i |

SCD Type 2 dimension'larda ayrıca `effective_from`, `effective_to` ve `is_current` bulunur.

## 3. Bütün fact'lerde ortak teknik alanlar

| Alan | Mantıksal tip | Açıklama |
|---|---|---|
| `<fact>_key` | bigint | Opsiyonel teknik fact anahtarı |
| `source_system` | text | Olayın/bakiyenin geldiği sistem |
| `source_record_id` | text | Kaynak lineage kimliği |
| `load_batch_id` | text | Yükleme çalışma kimliği |
| `loaded_at` | timestamp | Veri ambarına yükleme zamanı |

Fact dimension foreign key'leri `NOT NULL` hedefiyle tasarlanır; `Unknown (0)` ve `Not Applicable (-1)` üyeleri kontrollü biçimde kullanılır.

# Dimension tabloları

## `dim_date`

**Grain:** Bir takvim günü.

| Alan | Açıklama |
|---|---|
| `date_key` | `YYYYMMDD` biçiminde tarih anahtarı |
| `full_date` | Takvim tarihi |
| `day_of_month` | Ayın günü |
| `day_of_week` | Haftanın gün numarası |
| `day_name_tr` / `day_name_en` | İki dilli gün adı |
| `week_of_year` / `iso_week_year` | ISO hafta numarası ve ait olduğu hafta yılı. Hafta pazartesi başlar. |
| `month_number` | Ay numarası |
| `month_name_tr` / `month_name_en` | İki dilli ay adı |
| `quarter_number` | Çeyrek numarası |
| `calendar_year` | Takvim yılı |
| `is_weekend` | Hafta sonu göstergesi |
| `is_month_end` | Ayın son takvim günü göstergesi |
| `session_type` / `is_business_day` | Sentetik eğitim takviminde tam ve yarım gün açık, kapalı günlerde iş günü göstergesi false olur. |
| `previous_business_date_key` | İlgili tarihten kesin olarak önceki son açık seansın anahtarı. Kapsamın ilk günü olan 31 Aralık 2024'te NULL. |

Takvim 2025 yılının tamamını kapsar. Hafta sonları ve her ayın ikinci çarşambası kapalı, dördüncü cuması yarım gün, diğer hafta içi günleri tam gündür. Tarihli satırların kaynağı `SYNTHETIC_CALENDAR_V1` olarak etiketlenir. İki özel üyenin (`0`, `-1`) tarihi ve takvim nitelikleri NULL'dır. Gerçek kurun geçerlilik ve yayın tarihleri kur kaynağından gelir.

## `dim_customer`

**Grain:** Bir müşteri business key'inin bir SCD Type 2 geçerlilik sürümü.

| Alan | Açıklama | SCD davranışı |
|---|---|---|
| `customer_key` | Surrogate key | Teknik |
| `customer_id` | Sentetik müşteri business key'i | Type 0 |
| `customer_type` | Müşteri sınıfı | Günlük yüklemede Type 0 |
| `customer_status` | Aktif, pasif, kapalı | Type 2 |
| `segment_code` | MASS, AFFLUENT vb. | Type 2 |
| `acquisition_date` | Bankaya ilk müşteri olma tarihi | Type 0 |
| `birth_year_band` | Sentetik doğum yılı grubu | Type 0; kaynak düzeltmesi kontrollü yeniden yükleme gerektirir |
| `city_code` | Sentetik ikamet şehir kodu | Type 2 |
| `region_code` | Analitik bölge | Type 2 |
| `effective_from` / `effective_to` | Sürüm geçerlilik aralığı | Teknik |
| `is_current` | Güncel sürüm bayrağı | Teknik |

Doğrudan ad, T.C. kimlik numarası, telefon veya açık adres üretilmez.

Günlük yükleme aynı kaynağın aynı güne ait tam müşteri ve segment görüntülerini birlikte işler. İlk boyut sürümü ilk gözlem günü başlar. Edinim tarihi daha eski olan bir müşterinin o tarihteki şehri veya durumu yalnızca bugünkü görüntüsünden çıkarılamaz. Sonraki günlerde durum, şehir veya segment değişirse eski sürüm o gün kapanır ve yeni anahtar aynı gün geçerli olur. Değişim yoksa anahtar korunur.

Edinim tarihi ve müşteri tipi sabit kabul edilir. Segment geçmişi edinimden görüntü gününe kadar boşluksuz olmalıdır. Önceki yüklemede bilinen segment geçmişini değiştiren bir dosya reddedilir. Kaynak doğum yılı grubu ve ikamet bölgesi sağlamadığı için iki alan da NULL tutulur. Şube bölgesi müşterinin ikamet bölgesi olarak kullanılmaz.

## `dim_account`

**Grain:** Bir hesap business key'inin bir SCD Type 2 geçerlilik sürümü.

| Alan | Açıklama | SCD davranışı |
|---|---|---|
| `account_key` | Surrogate key | Teknik |
| `account_id` | Hesap business key'i | Type 0 |
| `customer_id` | Gözlem tarihinde kaynakta kayıtlı hesap sahibi | Type 2 |
| `account_status` | Mevcut kaynak sözleşmesinde ACTIVE veya CLOSED | Type 2 |
| `open_date` | Hesap açılış tarihi | Type 0 |
| `close_date` | Kapanış tarihi | Type 2 |
| `currency_code` | Hesabın sözleşme para birimi | Type 0 |
| `product_code` | Dönemsel ürün sınıfı | Type 2 |
| `servicing_branch_code` | Dönemsel servis şubesi | Type 2 |
| `is_technical_account` | Teknik hesap göstergesi | Type 1 |
| `effective_from` / `effective_to` | Sürüm geçerliliği | Teknik |
| `is_current` | Güncel sürüm | Teknik |

Hesabın ilk sürümü ilk gözlem günü başlar. Geçerlilik başlangıcı dahil, bitişi hariçtir. Günlük hesap ve şube geçmişi birlikte yüklenir. Atamalar açılıştan kapanışa kadar boşluksuz olmalıdır. Kapanış gününde yeni sürüm `CLOSED` durumuna geçer, kapanış tarihini taşır ve servis şubesi NULL olur. Güncel sürüm kapalı bir hesaba ait olabilir.

Teknik hesap işaretinin düzeltilmesi bütün sürümlere uygulanır. Bu düzeltmede mevcut anahtarlar ve ilk yükleme kayıtları korunur. İşlem eşleştirmesinde zaman damgasının İstanbul tarihi kullanılır. Kaynak sözleşmesi bloke durumunu henüz sağlamıyor.

## `dim_loan`

**Grain:** Bir kredi business key'inin bir SCD Type 2 sözleşme sürümü.

| Alan | Açıklama | SCD davranışı |
|---|---|---|
| `loan_key` | Surrogate key | Teknik |
| `loan_id` | Kredi business key'i | Type 0 |
| `currency_code` | Kullandırım para birimi | Type 0 |
| `customer_id` | Kredi sahibi business key'i | Type 0 |
| `product_code` | Kredi ürün kodu | Type 2 |
| `servicing_branch_code` | Servis şubesi | Type 2 |
| `disbursement_date` | İlk kullandırım tarihi | Type 0 |
| `maturity_date` | Sözleşme vade tarihi | Type 2 |
| `original_principal` | İlk sözleşme anaparası | Type 0 |
| `contractual_rate` | Sözleşme faiz oranı | Type 2 |
| `original_term_months` | Kullandırım ile ilk sözleşme bitişi arasındaki tam ay sayısı | İlk sözleşmeden türetilir ve korunur |
| `restructure_count` | Yeniden yapılandırma sayısı | Type 2 |
| `is_restructured` | Yeniden yapılandırma bayrağı | Type 2 |
| `effective_from` / `effective_to` | Sürüm geçerliliği | Teknik |
| `is_current` | Güncel sürüm | Teknik |

Kalan anapara, gecikme günü ve güncel durum burada değil, dönemsel fact'te tutulur.

Günlük yükleme kredi görüntüsünü aynı kaynak ve tarihin olaylarıyla eşleştirir. İlk gözlem kullandırım gününü ve `DISBURSED` olayını içermelidir. İstanbul gününe göre sıralanan her `RESTRUCTURED` olayı sayacı bir artırır. Gün içinde birden çok değişiklik varsa gün sonu için tek sürüm açılır. O güne ait kapanış veya kayıttan düşme, günlük durumla karşılaştırılır. Tek başına bu olaylar sözleşme sürümü açmaz.

Kaynak faiz oranı sağlamadığı için `contractual_rate` NULL kalır. İlk vade hesabında ay sonu kısaltmasına izin verilir. Örneğin 31 Ocak–28 Şubat 2025 bir aydır. Tam ay ilişkisi yoksa `original_term_months` NULL olur. Sonraki vade uzatmaları `maturity_date` alanında tarihlenir.

## `dim_product`

**Grain:** Bir ürün kodunun bir SCD Type 2 hiyerarşi sürümü.

| Alan | Açıklama |
|---|---|
| `product_key` | Surrogate key |
| `product_code` | Business key |
| `product_name` | Ürün adı |
| `product_domain` | DEPOSIT veya LOAN |
| `product_group` | Mevduat/kredi alt grubu |
| `product_category` | Üst ürün kategorisi |
| `product_status` | Aktif/pasif bilgisi kaynakta bulunmadığı için NULL |
| `effective_from` / `effective_to` / `is_current` | SCD Type 2 alanları |

Kaynak sistem, `src_product.product_code`, `product_family` ve geçerlilik tarihleri sürümün temelini oluşturur. Ürün adı ile tarihli grup ve kategori etiketleri `metadata/dimensional_model.yml` içinde sentetik olarak tanımlanır. Bir grup veya kategori değişikliği, geçerlilik tarihine ulaşan ilk katalog yüklemesinde yeni anahtar alır. Tam katalogdaki ad düzeltmesi tüm sürümlere uygulanır ve anahtarları korur.

Günlük hesap ve kredi görüntüsü kendi kaynak sistemi, ürün kodu ve görüntü tarihiyle eşleştirilir. Başlangıç günü sürüme dahildir, bitiş günü sonraki döneme aittir. `load_batch_id` ilk yüklemeyi, `last_batch_id` son değişikliği gösterir. Yükleme kaydındaki `matched_count`, kaynak dönemlerini tarihli hiyerarşiyle eşleştirince elde edilen sürüm sayısıdır.

## `dim_branch`

**Grain:** Bir şube kodunun bir SCD Type 2 organizasyon sürümü.

| Alan | Açıklama |
|---|---|
| `branch_key` | Surrogate key |
| `branch_code` | Business key |
| `branch_name` | Şube adı |
| `region_code` | Organizasyon bölgesi |
| `city_code` | Şehir kodu |
| `branch_status` | Aktif/kapalı |
| `open_date` / `close_date` | Şube yaşam döngüsü |
| `effective_from` / `effective_to` / `is_current` | SCD Type 2 alanları |

`src_branch` şube kodunu, bölgeyi ve bölge kaydının geçerlilik dönemini sağlar. Bölge değişince yeni anahtar açılır. Şube adları proje metadatasındaki sentetik etiketlerden gelir. Adın yazımı düzeltilirse her sürüm kendi anahtarını korur. Kaynakta şehir, faaliyet durumu ve şubenin açılış/kapanış tarihleri bulunmadığı için bu alanlar NULL tutulur.

Hesap için aynı kaynak sistemine ve görüntü gününe ait `src_account_branch_history` içinden o gün geçerli atama seçilir. Kredi için `src_loan.branch_code` kullanılır. Her iki durumda şube sürümü görüntü tarihinde çözülür. Hem atamada hem bölge sürümünde başlangıç günü dahildir, bitiş günü hariçtir.

## `dim_channel`

**Grain:** Bir kanal kodunun bir SCD Type 2 sınıflandırma sürümü.

| Alan | Açıklama |
|---|---|
| `channel_key` | Surrogate key |
| `channel_code` | Kaynak sistem içindeki iş anahtarı. Sentetik katalog MOBILE, INTERNET, ATM, POS ve BRANCH kodlarını kullanır. |
| `channel_name` | Kanal adı |
| `channel_group` | Dijital/fiziksel sınıf grubu |
| `is_digital` | Dijital kanal bayrağı |
| `is_customer_facing` | Müşteri kullanımına açık kanal bayrağı |
| `effective_from` / `effective_to` / `is_current` | SCD Type 2 alanları |

Kaynak, kanal sınıfını ve dijital bayrağını her dönem için sağlar. Kanal adı ve müşteriye açık olma bilgisi sentetik katalog için `metadata/dimensional_model.yml` dosyasında tanımlanır. Aynı kod farklı kaynaklarda ayrı anahtar alır. İşlem tarihindeki sürüm `[effective_from, effective_to)` aralığıyla seçilir. `is_current` açık uçlu sürümü gösterir. `load_batch_id` ilk yüklemeye, `last_batch_id` sürüme son dokunan katalog görüntüsüne bağlanır.

## `dim_currency`

**Grain:** Bir ISO para birimi.

| Alan | Açıklama |
|---|---|
| `currency_key` | Surrogate key |
| `currency_code` | TRY, USD, EUR |
| `currency_name` | Para birimi adı |
| `minor_unit` | Ondalık basamak sayısı |
| `is_reporting_currency` | TRY için true |

## `dim_transaction_type`

**Grain:** Bir işlem türü kodunun bir SCD Type 2 uygunluk sürümü.

| Alan | Açıklama |
|---|---|
| `transaction_type_key` | Surrogate key |
| `transaction_type_code` | İşlem türü business key'i |
| `transaction_type_name` | Kullanıcı dostu ad |
| `transaction_group` | Transfer, ödeme, nakit, ücret vb. |
| `is_financial` | Finansal hareket göstergesi |
| `is_active_customer_eligible` | Kaynak tür kataloğundaki `is_kpi_eligible` değeri. İşlem bazındaki uygunluk hesabının bir girdisi. |
| `rule_version` | Aynı kaynak ve tür kodu içinde sürümü tanımlayan geçerlilik başlangıç tarihi. |
| `effective_from` / `effective_to` / `is_current` | SCD Type 2 alanları |

`is_customer_initiated` olay düzeyinde `src_transaction` kaynağından gelir ve `stg.transaction` üzerinde korunur. MAP-010 bu alanı tekil işlemden okur. Boyutun ad ve grup etiketleri proje metadata'sından, finansal olma ve uygunluk bayrakları kaynak katalogdan gelir. Sürüm seçiminde İstanbul işlem tarihi başlangıç gününü içerir, bitiş gününü dışarıda bırakır.

## `dim_dq_rule`

**Grain:** Bir kalite kuralı kodunun bir mantıksal sürümü.

| Alan | Açıklama |
|---|---|
| `dq_rule_key` | Surrogate key |
| `rule_code` | Kalite kural business key'i |
| `rule_version` | Kalite kataloğunda kurala verilen mantıksal sürüm. İlk sürüm 1'dir. |
| `rule_name` | Kısa kural adı |
| `quality_dimension` | Completeness, uniqueness, validity, integrity vb. |
| `severity` | Critical, High, Medium |
| `severity_weight` | 5, 3 veya 1 |
| `is_blocking` | Kural başarısızlığında varsayılan yayın politikası. TRUE yayını durdurur, FALSE uyarı üretir, NULL kararı eşik değerlendirmesine bırakır. |
| `target_dataset` | Kontrol edilen veri seti |
| `rule_expression` | Katalogdaki test tanımlayıcısı |
| `threshold_profile`, `threshold_definition` | Sürüme ait eşik profilinin adı ve yükleme anındaki tanımı |
| `domain`, `affected_products` | Kuralın alanı ve sonucundan etkilenen yayın hedefleri |

## `dim_indicator`

**Grain:** Bir dış gösterge kodunun bir SCD Type 2 tanım sürümü.

| Alan | Açıklama |
|---|---|
| `indicator_key` | Surrogate key |
| `indicator_code` | İç gösterge kodu |
| `source_organization` | TCMB, BDDK veya TBB |
| `source_series_code` | Kaynak seri kodu |
| `indicator_name_tr` / `indicator_name_en` | İki dilli ad |
| `frequency_code` | Günlük, aylık, çeyreklik |
| `unit_code` | TRY, yüzde, oran, endeks vb. |
| `aggregation_semantics` | Stok, akış, ortalama, oran |
| `effective_from` / `effective_to` / `is_current` | SCD Type 2 alanları |

# Fact tabloları

## `fact_account_balance_daily`

| Alan | Rol / açıklama |
|---|---|
| `balance_date_key` | `dim_date` FK |
| `customer_key` | Tarihe göre çözülen `dim_customer` FK |
| `account_key` | Tarihe göre çözülen `dim_account` FK |
| `product_key` | Tarihe göre çözülen `dim_product` FK |
| `branch_key` | Tarihe göre çözülen `dim_branch` FK |
| `currency_key` | `dim_currency` FK |
| `ledger_balance_original` | Kaynak para birimi defter bakiyesi |
| `available_balance_original` | Kaynak para birimi kullanılabilir bakiye |
| `fx_rate_to_try` | Kullanılan kur |
| `fx_rate_date_key` | Gerçekte kullanılan kur tarihi |
| `ledger_balance_try` | TRY eşdeğeri defter bakiyesi |
| `available_balance_try` | TRY eşdeğeri kullanılabilir bakiye |
| `record_count` | Mutabakat için sabit 1 |

## `fact_transaction`

| Alan | Rol / açıklama |
|---|---|
| `transaction_date_key` | `dim_date` FK |
| `transaction_timestamp` | Olay zamanı |
| `customer_key` | `dim_customer` FK veya özel üye |
| `account_key` | `dim_account` FK |
| `product_key` / `branch_key` | Tarihsel ürün ve şube FK'leri |
| `channel_key` | `dim_channel` FK |
| `currency_key` | `dim_currency` FK |
| `transaction_type_key` | `dim_transaction_type` FK |
| `transaction_id` | Degenerate business key |
| `original_transaction_id` | Reversal için orijinal olay referansı |
| `transaction_status_code` | Başarılı, başarısız, iptal, reversal |
| `debit_credit_code` | Debit/credit yönü |
| `amount_original` | Pozitif kaynak tutarı |
| `signed_amount_original` | Yön işaretli kaynak tutarı |
| `fx_rate_to_try` / `fx_rate_date_key` | Dönüşüm kanıtı |
| `amount_try` / `signed_amount_try` | TRY eşdeğeri |
| `eligible_transaction_count` | KPI uygun ise 1, değilse 0 |

## `fact_loan_snapshot_monthly`

| Alan | Rol / açıklama |
|---|---|
| `snapshot_date_key` | Ay sonu `dim_date` FK |
| `customer_key` | Tarihsel müşteri FK |
| `loan_key` | Tarihsel kredi sözleşmesi FK |
| `product_key` / `branch_key` | Tarihsel ürün ve şube FK'leri |
| `currency_key` | Para birimi FK |
| `outstanding_principal_original` | Ödenmemiş anapara |
| `outstanding_principal_try` | TRY eşdeğeri ödenmemiş anapara |
| `accrued_interest_original` | Tahakkuk etmiş faiz |
| `past_due_principal_original` | Vadesi geçmiş anapara |
| `days_past_due` | Snapshot tarihindeki gecikme günü |
| `delinquency_bucket_code` | 0, 1–29, 30–59, 60–89, 90+ |
| `is_par30` | 30+ gecikme bayrağı |
| `is_npl` | 90+ gecikme proje bayrağı |
| `is_written_off` | Aktif portföyden ayrılan write-off bayrağı |
| `loan_count` | Kredi adedi için sabit 1 |

## `fact_loan_payment_allocation`

| Alan | Rol / açıklama |
|---|---|
| `payment_date_key` | `dim_date` FK |
| `customer_key` / `account_key` / `loan_key` | İlgili entity FK'leri |
| `product_key` / `branch_key` / `channel_key` | Analiz FK'leri |
| `currency_key` | Para birimi FK |
| `payment_id` | Ödeme olayı degenerate key'i |
| `allocation_seq` | Ödeme içindeki dağıtım sıra numarası |
| `installment_no` | Taksit referansı |
| `source_transaction_id` | Varsa hesap işlem referansı |
| `principal_paid_original` | Tahsil edilen anapara |
| `interest_paid_original` | Tahsil edilen faiz |
| `fee_paid_original` | Tahsil edilen ücret/ceza |
| `total_allocation_original` | Dağıtım toplamı |
| `fx_rate_to_try` / `fx_rate_date_key` | Dönüşüm kanıtı |
| `total_allocation_try` | TRY eşdeğeri toplam |

## `fact_fx_rate_daily`

| Alan | Rol / açıklama |
|---|---|
| `rate_date_key` | Kur gözlem tarihi |
| `currency_key` | Para birimi FK |
| `rate_type_code` | Alış/satış/ortalama gibi kur tipi |
| `rate_to_try` | Bir birim döviz için TRY değeri |
| `publication_timestamp` | Kaynak yayın zamanı |
| `is_fallback_eligible` | Son iş günü kuralında kullanıma uygunluk |

## `fact_external_indicator_observation`

| Alan | Rol / açıklama |
|---|---|
| `source_system` / `dataset_code` | Kaynak sistemi ve makro veya sektör veri seti |
| `indicator_code` | Katalogdaki kaynak ad alanlı gösterge kodu |
| `observation_date_key` | Gösterge dönemi tarihi |
| `publication_date_key` / `published_at` | İstanbul yayın günü ve kaynak yayın anı |
| `indicator_key` | Gözlem tarihinde geçerli `dim_indicator` FK |
| `observation_value` | Kaynak gösterge değeri |
| `unit_code` / `source_label` | Kaynak birim ve yayın etiketi |
| `revision_number` | Revizyon sırası |
| `is_latest_revision` | `dw.v_external_indicator_observation` görünümündeki en yüksek yüklü revizyon bayrağı |
| `source_observation_id` | İlk snapshot kimliği ve ham satır numarasından üretilen lineage kimliği |

## `fact_data_quality_result`

| Alan | Rol / açıklama |
|---|---|
| `run_date_key` | Değerlendiricinin bildirdiği mantıksal kalite çalışma tarihi |
| `dq_rule_key` | `dim_dq_rule` FK |
| `rule_code` | Sürümden bağımsız kural kimliği |
| `pipeline_run_id` | Tamamlanmış özgün `audit.pipeline_run` kimliği |
| `dataset_code` | Pipeline kaydındaki veri seti |
| `records_evaluated` | Kontrol edilen satır sayısı |
| `records_failed` | Başarısız satır sayısı |
| `pass_rate` | `(evaluated-failed)/evaluated`, payda sıfırsa NULL |
| `severity_weight` | Çalışma anındaki ağırlık |
| `is_blocking_failure` | Yayın durdurma sonucu |
| `status` | `NOT_EVALUATED`, `PASS`, `WARN` veya `FAIL`. `FAIL` bloklayıcı sonucu gösterir. |
| `quarantine_snapshot_id` | Aynı run ve kural için yayımlama anında mevcut karantina kanıtı. Ayrıntılar `audit.quarantine_inventory` içinde. |

## Toplamsallık uyarıları

- `ledger_balance_try` ve `outstanding_principal_try` tarihler arasında toplanmaz.
- `days_past_due`, `fx_rate_to_try`, `pass_rate` ve KPI oranları toplanmaz.
- PAR30/NPL, bayrakların ortalaması olarak değil bakiye payı/paydasından hesaplanır.
- Dış gösterge değerleri `aggregation_semantics` bilgisi okunmadan aggregate edilmez.
