# Anahtar ve Slowly Changing Dimension Stratejisi

## 1. Business key ve surrogate key ayrımı

**Business key**, operasyonel sistemin ürettiği müşteri, hesap veya kredi kimliğidir. **Surrogate key**, veri ambarının dimension satırlarını ve tarihsel sürümlerini tanımlamak için ürettiği anlamsız teknik anahtardır.

Örnek:

| customer_key | customer_id | segment | effective_from | effective_to | is_current |
|---:|---|---|---|---|---|
| 101 | C1001 | MASS | 2025-01-01 | 2026-03-01 | false |
| 209 | C1001 | AFFLUENT | 2026-03-01 | 9999-12-31 | true |

`customer_id` değişmemesine rağmen müşteri segmentinin iki tarihsel sürümü iki farklı `customer_key` ile temsil edilir.

## 2. Surrogate key kuralları

- Dimension primary key'leri sayısal ve anlamsız olacaktır.
- Kaynak business key aynı dimension içinde ayrıca ve görünür biçimde korunacaktır.
- Fact tablolarındaki dimension foreign key'leri `NOT NULL` hedefiyle tasarlanacaktır.
- SCD Type 2 lookup; business key ve fact iş tarihiyle yapılacaktır.
- Kaynak anahtarları sistemler arasında aynı görünse bile `source_system` olmadan evrensel kabul edilmeyecektir.
- Teknik key üretimi kaynak sırasına veya dosya satır numarasına bağlanmayacaktır.

## 3. Ayrılmış özel dimension üyeleri

| Key | Üye | Kullanım |
|---:|---|---|
| `0` | Unknown / Late Arriving | Business key mevcut fakat dimension kaydı henüz gelmemiş veya çözülememiş |
| `-1` | Not Applicable | İlgili dimension iş olayı için anlamlı değil; örneğin teknik sistem işleminde müşteri |

Geçersiz bir kaynak kaydını `Unknown` üyesine bağlayıp sessizce yayımlamak kabul edilmez. Geçersiz kayıt kalite/karantina sürecine yönlendirilir. `0` yalnızca kontrollü late-arriving senaryosu içindir.

## 4. Late-arriving dimension yaklaşımı

1. Fact kaydının business key'i bulunur.
2. Uygun dimension sürümü yoksa fact `0` anahtarına bağlanır ve kalite olayı üretilir.
3. Parasal önem veya kural seviyesine göre mart yayımlaması durdurulabilir.
4. Dimension geldiğinde fact deterministik olarak yeniden key'lenir.
5. Yeniden key'leme batch ve önce/sonra anahtar bilgisiyle audit edilir.

Hiçbir fact yalnızca dimension kaydı geç geldiği için sessizce silinmez.

## 5. SCD geçerlilik standardı

- Geçerlilik aralığı `[effective_from, effective_to)` biçimindedir.
- Başlangıç dahildir, bitiş dahil değildir.
- Güncel satır için `effective_to = 9999-12-31` kullanılır.
- Aynı business key için geçerlilik dönemleri çakışamaz.
- Aynı business key için yalnızca bir `is_current = true` satırı olabilir.
- Type 2 değişiklikleri `record_hash` karşılaştırmasıyla tespit edilebilir.

## 6. Dimension bazında SCD kararları

### `dim_customer`

| Attribute grubu | Davranış |
|---|---|
| `customer_id`, acquisition date | Type 0 — değişmez |
| Segment, müşteri durumu, şehir/bölge | Type 2 — tarihçe tutulur |
| Yazım/etiket düzeltmeleri | Type 1 — geçmiş düzeltilir |

### `dim_account`

| Attribute grubu | Davranış |
|---|---|
| `account_id`, açılış tarihi, hesap para birimi | Type 0 |
| Hesap durumu, servis şubesi, ürün sınıfı | Type 2 |
| Açıklama/etiket düzeltmeleri | Type 1 |

### `dim_loan`

| Attribute grubu | Davranış |
|---|---|
| `loan_id`, müşteri sahipliği, ilk kullandırım tarihi | Type 0 |
| Sözleşme vadesi/oranı, yeniden yapılandırma durumu, servis şubesi | Type 2 |
| Teknik etiket düzeltmeleri | Type 1 |

Kalan vade, bakiye ve gecikme günü dimension attribute değildir; zamanla değişen ölçüler olarak kredi snapshot fact'inde tutulur.

### `dim_product`

- Ürün grubu, kategori ve hiyerarşi değişiklikleri Type 2'dir.
- Yalnızca yazım düzeltmeleri Type 1'dir.

### `dim_branch`

- Bölge, statü ve organizasyon hiyerarşisi Type 2'dir.
- Şube adı yazım düzeltmesi Type 1 olabilir.

### Diğer dimension'lar

| Dimension | Davranış |
|---|---|
| `dim_date` | Type 0 |
| `dim_currency` | Type 0 |
| `dim_channel` | Type 2; dijital/fiziksel sınıflandırma tarihçesi korunur |
| `dim_transaction_type` | Type 2; KPI uygunluk değişikliği yeni sürüm üretir |
| `dim_dq_rule` | Her mantıksal değişiklik yeni `rule_version` üretir |
| `dim_indicator` | Tanım, birim, sıklık veya kaynak değişikliği Type 2 |

## 7. Fact key-resolution örneği

Bir müşteri 1 Mart 2026'da `MASS` segmentinden `AFFLUENT` segmentine geçtiyse:

- 15 Şubat işlemi eski müşteri sürümünün `customer_key` değerini,
- 15 Mart işlemi yeni müşteri sürümünün `customer_key` değerini

kullanır. Dashboard bugünkü segmenti geçmişe uygulamaz.

## 8. Anahtar kalite kontrolleri

- Dimension business key + geçerlilik başlangıcı tekil olmalıdır.
- Type 2 dönemleri çakışmamalıdır.
- Fact foreign key'lerinin tamamı dimension veya ayrılmış özel üyelere bağlanmalıdır.
- `-1` yalnızca belgeyle tanımlanmış not-applicable durumlarında kullanılmalıdır.
- `0` key oranı veri seti ve batch bazında izlenmelidir.
- Kaynak business key fact üzerinde lineage alanı olarak korunmalıdır.
