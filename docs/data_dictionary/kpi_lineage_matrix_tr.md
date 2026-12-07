# KPI Lineage Matrisi

Bu belge, yönetim KPI'larını Power BI martından analitik fact'e ve operasyonel kaynağa kadar izler. Kolon düzeyinde eşleme, kural kimliği ve mutabakat bağı `metadata/source_to_target.yml` ile `docs/architecture/source_to_target_mapping_tr.md` içinde tutulur.

| KPI | Hedef mart | Ana analitik kaynak | Conformed dimension | Operasyonel kaynak | Hesaplama ilkesi |
|---|---|---|---|---|---|
| Toplam mevduat | `mart_executive_kpi_monthly` | `fact_account_balance_daily` | Date, Customer, Account, Product, Branch, Currency | Account, daily balance, FX | Seçilen tarihte aktif mevduat hesaplarının `ledger_balance_try` toplamı |
| Brüt kredi bakiyesi | `mart_executive_kpi_monthly` | `fact_loan_snapshot_monthly` | Date, Customer, Loan, Product, Branch, Currency | Loan, instalment, payment allocation, status, FX | Ay sonu aktif kredi `outstanding_principal_try` toplamı |
| Kredi/mevduat | `mart_executive_kpi_monthly` | İki bakiye fact'i | Date ve ortak kırılımlar | Yukarıdaki iki kaynak seti | Brüt kredi / toplam mevduat; oranlar toplanmaz |
| PAR30 | `mart_portfolio_quality_monthly` | `fact_loan_snapshot_monthly` | Date, Customer, Loan, Product, Branch | Loan, instalment, payment allocation | `is_par30` bakiyesi / aktif brüt kredi bakiyesi |
| NPL oranı | `mart_portfolio_quality_monthly` | `fact_loan_snapshot_monthly` | Date, Customer, Loan, Product, Branch | Loan, instalment, payment allocation, status | `is_npl` bakiyesi / aktif brüt kredi bakiyesi |
| Aktif müşteri | `mart_customer_activity_monthly` | `fact_transaction` | Date, Customer, Account, Transaction Type | Customer, account, transaction | Son 30 günde uygun başarılı işlemi olan tekil müşteri |
| Dijital işlem payı | `mart_channel_adoption_monthly` | `fact_transaction` | Date, Customer, Channel, Transaction Type | Transaction, channel | Dijital uygun işlem adedi / tüm uygun işlem adedi |
| Aylık bakiye büyümesi | `mart_executive_kpi_monthly` | Bakiye ve kredi snapshot fact'leri | Date, Product, Branch, Customer | Balance/loan source setleri | Cari ay sonu ile önceki ay sonu değişimi |
| İşlem adedi/tutarı | `mart_channel_adoption_monthly` | `fact_transaction` | Date, Customer, Account, Channel, Currency | Transaction, FX | Uygun işlem count bayrağı ve `amount_try` toplamı |
| Veri kalite skoru | `mart_data_quality_run` | `fact_data_quality_result` | Date, DQ Rule | Run ve veri seti bazında kural sonuçları | Değerlendirilen kuralların önem ağırlıklı satır geçme oranı (%). Yayın engeli `is_blocking_failure`, uyarı `status` alanından izlenir. |

## Kritik lineage kararları

### Stok KPI'ları

Toplam mevduat ve brüt kredi belirli bir tarihteki stok değerleridir. Farklı tarihlerdeki değerler toplanmaz. Aylık trend için her ay sonu ayrı gözlem olarak gösterilir.

### Oran KPI'ları

Kredi/mevduat, PAR30, NPL ve dijital pay önceden hesaplanmış oranların ortalamasıyla üretilmez. Her filtre bağlamında pay ve payda tekrar hesaplanır.

### Tarihsel kırılımlar

Müşteri segmenti ve şube kırılımları fact tarihine uygun SCD Type 2 dimension sürümünden gelir. Güncel segment geçmiş işlemlere uygulanmaz.

### Döviz dönüşümü

Her parasal fact hem kaynak tutarı hem TRY eşdeğerini ve kullanılan kur tarihini taşır. Tatil gününde son geçerli iş günü kuru kullanıldığı görünür kalır.

### Kalite etkisi

Bir KPI'ın kaynak fact'inde bloklayıcı kalite hatası varsa mart ve Power BI yenilemesi güvenilir sonuç olarak yayımlanmaz.

## Uygulama aşamasında eklenecek ayrıntılar

- Fiziksel PostgreSQL veri tipleri, null constraint ve indeksler
- Çalışır SQL/dbt model adları ve mutabakat sorguları
- Golden fixture ve örnek çıktı kanıtları
