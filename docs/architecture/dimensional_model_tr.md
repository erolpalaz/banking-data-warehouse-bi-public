# Boyutsal Veri Modeli

## 1. Tasarım amacı

Operasyonel kaynaklar işlem gerçekleştirmek için, analitik veri ambarı ise ölçmek ve karşılaştırmak için tasarlanır. Bu nedenle kaynak tablolar Power BI'a doğrudan bağlanmayacaktır. Kaynaklar temizlenip ortak boyutlar ve ölçüm fact'leri üzerinden yıldız şemaya dönüştürülecektir.

## 2. Analitik katmanlar

| Şema | Amaç | Temel kural |
|---|---|---|
| `raw` | Kaynak verinin değişmeden saklanması | İş kuralı uygulanmaz; ingestion metadata eklenir |
| `stg` | Tip, kod, tarih ve temel kalite standardizasyonu | Kaynak grain korunur |
| `dw` | Conformed dimension ve atomic/periodic fact tabloları | Tekil grain ve surrogate key kullanılır |
| `mart` | Yönetim ve Power BI kullanımına hazır veri ürünleri | KPI kataloğuna bağlı aggregate modeller |
| `audit` | Batch, kalite, mutabakat ve lineage kayıtları | Yükleme kanıtı ve yayın kapısı |

## 3. Onaylı dimension tabloları

| Dimension | Business key | SCD | İş amacı |
|---|---|---|---|
| `dim_date` | `full_date` | Type 0 | Gün, ay, çeyrek, yıl ve ay sonu takvimi |
| `dim_customer` | `customer_id` | Type 2 | Segment, durum ve coğrafya tarihçesi |
| `dim_account` | `account_id` | Type 2 | Hesap yaşam döngüsü, ürün ve servis şubesi tarihçesi |
| `dim_loan` | `loan_id` | Type 2 | Kredi sözleşmesi ve yeniden yapılandırma tarihçesi |
| `dim_product` | `product_code` | Type 2 | Ürün grubu ve hiyerarşi tarihçesi |
| `dim_branch` | `branch_code` | Type 2 | Şube, bölge ve durum tarihçesi |
| `dim_channel` | `channel_code` | Type 2 | Mobil, internet, ATM, POS ve şube sınıflandırma tarihçesi |
| `dim_currency` | `currency_code` | Type 0 | ISO para birimi referansı |
| `dim_transaction_type` | `transaction_type_code` | Type 2 | Finansal/teknik ve KPI uygunluk sınıfı tarihçesi |
| `dim_dq_rule` | `rule_code + rule_version` | Versioned | Kalite kuralı, önem seviyesi ve yayın etkisi |
| `dim_indicator` | `indicator_code` | Type 2 | Dış gösterge tanımı, kaynak, sıklık ve birim tarihçesi |

## 4. Onaylı fact tabloları ve grain

### `fact_account_balance_daily`

**Grain:** Bir hesap + bir bakiye tarihi + bir para birimi.

Temel foreign key'ler: tarih, müşteri, hesap, ürün, şube ve para birimi.

Temel ölçüler:

- Kaynak para birimi defter bakiyesi
- Kaynak para birimi kullanılabilir bakiye
- Kullanılan TRY kuru
- TRY eşdeğeri defter bakiyesi
- TRY eşdeğeri kullanılabilir bakiye

Bu bir **periodic snapshot fact** tablosudur. Bakiyeler aynı tarih içinde hesap, şube ve ürünler arasında toplanabilir; farklı tarihler boyunca toplanamaz.

### `fact_transaction`

**Grain:** Kaynaktaki bir finansal işlem olayı. Reversal ayrı olaydır.

Temel foreign key'ler: işlem tarihi, müşteri, hesap, ürün, şube, kanal, para birimi ve işlem türü.

Temel ölçüler:

- Kaynak para birimi tutarı
- İmzalı kaynak tutarı
- TRY eşdeğeri tutar
- Uygun işlem adet bayrağı

`transaction_id` ve `original_transaction_id` degenerate dimension olarak fact üzerinde korunur.

### `fact_loan_snapshot_monthly`

**Grain:** Ay sonu tarihinde bir kredi sözleşmesi.

Temel foreign key'ler: snapshot tarihi, müşteri, kredi, ürün, servis şubesi ve para birimi.

Temel ölçüler:

- Ödenmemiş anapara
- TRY eşdeğeri ödenmemiş anapara
- Tahakkuk etmiş faiz
- Gecikmiş anapara
- Gecikme günü
- PAR30 ve NPL bayrakları

Bu bir **periodic snapshot fact** tablosudur. Kredi bakiyesi aynı ay sonunda toplanabilir; aylar boyunca toplanamaz.

### `fact_loan_payment_allocation`

**Grain:** Bir kredi ödemesinin bir taksite yapılan dağıtım satırı.

Temel foreign key'ler: ödeme tarihi, müşteri, kredi, ürün, şube, kanal ve para birimi.

Temel ölçüler:

- Tahsil edilen anapara
- Tahsil edilen faiz
- Tahsil edilen ücret/ceza
- TRY eşdeğeri toplam dağıtım

`payment_id`, `allocation_seq` ve `installment_no` fact üzerinde degenerate alan olarak korunur.

### `fact_fx_rate_daily`

**Grain:** Bir kur tarihi + bir para birimi + bir kur türü.

Temel ölçü `rate_to_try` değeridir. Kur oranı toplanamaz; dönüşümde lookup değeri olarak kullanılır.

### `fact_external_indicator_observation`

**Grain:** Bir gösterge + bir gözlem dönemi + bir yayın/revizyon sürümü.

Temel ölçü gösterge değeridir. Oran, endeks ve stok değerleri kendi birim metadata'sıyla yorumlanır; kör biçimde toplanmaz.

### `fact_data_quality_result`

**Grain:** Bir kalite kuralı + bir veri seti + bir pipeline çalışma kimliği.

Temel ölçüler:

- Kontrol edilen satır sayısı
- Başarısız satır sayısı
- Başarı oranı
- Önem ağırlığı
- Bloklayıcı hata bayrağı

## 5. Ölçülerin toplamsallığı

| Ölçü grubu | Tür | Doğru kullanım |
|---|---|---|
| İşlem ve ödeme tutarları | Additive | Uyumlu para birimi ve filtrelerde tüm boyutlarda toplanabilir |
| Hesap/kredi bakiyesi | Semi-additive | Aynı tarih içinde toplanabilir; tarihler arasında toplanamaz |
| Gecikme günü | Non-additive | Toplanmaz; maksimum, dağılım veya bakiye ağırlıklı analiz yapılır |
| Oranlar | Non-additive | Pay ve paydadan yeniden hesaplanır |
| FX oranı | Non-additive | Lookup/dönüşüm amacıyla kullanılır |
| DQ pass rate | Non-additive | Başarılı/toplam ağırlıklardan yeniden hesaplanır |

## 6. Fact foreign-key çözüm zamanı

SCD Type 2 dimension anahtarı her zaman fact'in iş tarihine göre bulunur:

- İşlem fact'i: `transaction_timestamp`
- Günlük bakiye fact'i: `balance_date`
- Kredi snapshot fact'i: `snapshot_date`
- Ödeme fact'i: `payment_date`
- Dış gösterge: `observation_date`

Bu yöntem geçmiş raporların güncel müşteri segmenti veya güncel şube bilgisiyle yanlış yeniden sınıflanmasını önler.

## 7. Yayımlanacak martlar

| Mart | Grain | Hedef kullanım |
|---|---|---|
| `mart_executive_kpi_monthly` | Ay sonu + KPI + kırılım türü/değeri + gerektiğinde balance_type | Yönetici özet ekranı; mevduat/kredi büyümesi ayrı seri |
| `mart_portfolio_quality_monthly` | Ay sonu + ürün + segment + şube + gecikme bandı | PAR30/NPL analizi |
| `mart_customer_activity_monthly` | Ay + segment + şube | Aktif müşteri eğilimi |
| `mart_channel_adoption_monthly` | Ay + kanal + segment | Dijital kanal payı |
| `mart_branch_performance_monthly` | Ay sonu + şube | Şube mevduat, kredi ve aktivite görünümü |
| `mart_data_quality_run` | Pipeline run + veri seti + önem seviyesi | Kalite operasyon ekranı |
| `mart_sector_context_monthly` | Ay + gösterge | Banka ve sektör eğilim bağlamı |

## 8. Model sınırı

Day 3 mantıksal boyutsal modeli tamamlar. PostgreSQL veri tipleri, index, partition, constraint ve fiziksel DDL kararları daha sonraki teknik tasarım aşamasında verilecektir.
