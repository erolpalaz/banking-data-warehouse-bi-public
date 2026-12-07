# Kaynak–Hedef Eşleme ve Veri Sözleşmesi — Hafta 1

## Sınır ve okuma kılavuzu

Bu bir **mantıksal sözleşmedir**, çalışır ETL veya gerçek banka bağlantısı değildir. Alan tipleri, iş anahtarları ve yenilenme düzeni `metadata/source_contracts.yml`; 20 dönüşüm bağı, kalite kuralı ve mutabakat bağlantısı `metadata/source_to_target.yml` dosyasında tutulur. `raw` kayıtları değiştirilmez, `stg` tip standardizasyonu kaynak grain'ini korur, `dw` tarihsel dimension/fact çözümlerini yapar, `mart` KPI'ları üretir. Her kaynak satırında batch, kaynak ve hash metadata'sı tutulacaktır.

| Kaynak alanları | Staging | Hedef alan/ölçü | İş kuralı | Kontrol |
|---|---|---|---|---|
| `src_daily_account_balance.account_id/balance_date/currency_code/ledger_balance` | `stg_daily_account_balance` | `fact_account_balance_daily.ledger_balance_original` | Grain tekil, tutar decimal olarak korunur | ACC-004, REC-002 |
| `src_account.*`, `src_account_branch_history.branch_code`, `src_customer_segment_history.segment_code` | İlgili `stg_*` | Bakiye fact'inin tarihsel FK'leri | Bakiye tarihinde SCD2 aralık eşlemesi | ACC-007, DWH-004 |
| `src_fx_rate.rate_to_try/rate_date`, bakiye tarih/para birimi | `stg_fx_rate` | `fx_rate_to_try`, `fx_rate_date_key`, `ledger_balance_try` | MID kur; TRY=1; aynı gün yoksa önceki iş günü, en çok 5 takvim günü | REF-005/008, DWH-005 |
| `src_transaction.amount/direction/status/type/channel/customer_id` | `stg_transaction` | `fact_transaction.amount_try/eligible_transaction_count` | Tüm olaylar fact'te, uygunluk ayrı bayrak; martta cutoff'a kadar reversal anti-join | TRX-009, REC-003/006 |
| `src_loan.disbursed_principal`, `src_loan_payment_allocation.principal_paid`, `src_loan_status_event.principal_writeoff` | İlgili `stg_*` | `fact_loan_snapshot_monthly.outstanding_principal_original` | Kullandırım − anapara tahsilatı − write-off; MVP kapitalizasyon=0 | LOA-010, REC-004 |
| `src_loan_installment.due_date/scheduled_principal/scheduled_interest`, ödeme dağıtımları | İlgili `stg_*` | `days_past_due/is_par30/is_npl` | Ay sonunda bakiyesi >0,01 olan en eski vadesi geçmiş taksitin gecikmesi | LOA-005, DWH-006 |
| `src_loan_payment.payment_total`, dağıtım bileşenleri | `stg_loan_payment*` | `fact_loan_payment_allocation.total_allocation_original` | Ödeme başına tutar dağıtım toplamına eşit; farklı para birimi karıştırılmaz | LOA-008, REC-005 |
| Kural kataloğu ve kalite çalışma sonuçları | `audit` | `fact_data_quality_result` → `mart_data_quality_run` | 5/3/1 ağırlık ve kritik hard-gate ayrı | REC-006 |

## KPI → mart → fact → kaynak izi

| KPI | Mart | Fact ve ölçü | Kaynak alanı zinciri |
|---|---|---|---|
| 001 Toplam mevduat | executive | account balance: ledger TRY | balance.ledger_balance → FX.rate_to_try; account.status/technical/product |
| 002 Brüt kredi | executive | loan snapshot: outstanding TRY | loan.disbursed_principal − allocation.principal_paid − status.principal_writeoff → FX |
| 003 Kredi/mevduat | executive | 002 / 001 | iki stok fact'i aynı ay sonu ve aynı filtre bağlamında, fact-to-fact BI ilişkisi olmadan |
| 004 PAR30 | portfolio quality | loan snapshot: balance, DPD | installment.due_date/scheduled amounts − allocation → DPD; loan principal |
| 005 NPL | portfolio quality | loan snapshot: balance, DPD | 004 ile aynı; proje içi 90+ gün eşiği |
| 006 Aktif müşteri | customer activity | transaction: eligible count, distinct customer | transaction.customer_id/timestamp/status → type.is_financial/is_kpi_eligible |
| 007 Dijital pay | channel adoption | transaction: eligible count | transaction.channel_code → channel.is_digital, uygunluk pay/payda |
| 008 Aylık büyüme | executive | deposit/loan ayrı stok serileri | 001 ve 002'nin cari/önceki ay sonu değerleri; balance_type ayrımı |
| 009 İşlem adedi/tutarı | channel adoption | transaction: eligible count, gross amount TRY | transaction.amount/status/direction → FX; yalnız uygun olay |
| 010 DQ skoru | data quality run | DQ result: evaluated/failed/weight | data_quality_rules.yml + audit sonuçları; kaynak operasyonel veri değil kural çalıştırmaları |

## Kesinleşen dönüşüm ayrıntıları

- Tüm iş tarihleri Europe/Istanbul iş günü kapanışına göre yorumlanır; zaman damgası timezone-aware saklanır. 30 günlük aktif müşteri penceresi `[D-29, D]` dahilidir. Ay sonu raporunda D ayın son günüdür.
- TRY dönüşümünde kullanılan **gerçek kur tarihi** korunur; dönüşüm decimal aritmetik ile yapılır ve yalnız yayımlanan TRY tutarına iki ondalık uygulanır. Farklı kaynak para birimlerindeki tutarlar TRY'ye çevrilmeden toplanmaz. Resmî kur serisi, kur türü ve kullanım izni teknik uygulama başlamadan doğrulanacaktır.
- Kredi anaparasına olağan faiz tahakkuku eklenmez. MVP'de kapitalizasyon, yeni kullandırım, kısmi write-off dışındaki karmaşık olaylar üretilmez. Çözülmemiş/negatif bakiye sessizce sıfıra kırpılmaz.
- Reversal ve orijinal olay fact'te kalır. Temel uygunluk bayrağı reversal olayında 0'dır; rapor martı **rapor cutoff'una kadar** terslenmiş orijinali de anti-join ile hariç tutar. Sonradan gelen reversal için tarihsel mart yeniden hesaplanır; eski çalıştırma/audit izi tutulur. Bu seçim gross müşteri aktivitesi raporuna yöneliktir; muhasebe net hacmi değildir.
- SCD2 join koşulu `effective_from <= event_date < effective_to` olup geçmişe bugünkü segment/şube uygulanmaz. `src_customer`, `src_account`, `src_loan` güncel kaynak tabloları için her günlük çekimin `source_extract_date` ile immutable raw snapshot'ı zorunludur; tarihsel status ancak bu sürümlerden çözülür. Geç gelen dimension ve unknown key uyarısı audit edilir; kritik parasal ürün yayın kapısına takılabilir.
- `src_macro_indicator` ve `src_sector_benchmark` gözlemleri kaynak ad alanıyla benzersizleştirilen gösterge kodları, kaynak etiketleri ve revizyonlarıyla ayrı kalır; sentetik banka müşteri verisiyle kişi düzeyinde birleştirilmez. Henüz resmî kaynak verisi indirilmemiştir.

## Haftaya devreden teknik doğrulama

Alan eşlemesi katalog düzeyinde denetlenmiştir. SQL/dbt dönüşümleri, fiziksel DDL, gerçek kur seçimi, tamsayı/ondalık hassasiyeti, kaynak payload örnekleri ve golden KPI sonuçları henüz çalıştırılmamıştır. Hafta 2'de bunlar somut fixture ve sorgularla test edilecektir.
