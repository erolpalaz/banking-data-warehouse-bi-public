# Kaynak Sistem Envanteri — Day 2 Onaylı Model

## Tasarım ilkesi

Kaynaklar gerçek bir bankanın fiziksel sistemlerini birebir taklit etmez. Amaç; bankacılıkta görülen veri parçalanmasını, farklı iş anahtarlarını, yenilenme sıklıklarını ve kalite risklerini kontrollü biçimde simüle etmektir.

## 1. CRM/KYC kaynağı

| Kaynak tablo | Grain | Business key | Beklenen yenilenme | Amaç |
|---|---|---|---|---|
| `src_customer` | Müşteri başına bir güncel kayıt | `customer_id` | Günlük | Müşteri başlangıç ve durum bilgileri |
| `src_customer_segment_history` | Müşteri-segment geçerlilik dönemi | `customer_id + valid_from` | Günlük | Segment değişim tarihçesi |

Temel alanlar: müşteri tipi, edinim tarihi, durum, doğum yılı bandı, şehir/bölge, segment, risk dışında kullanılabilecek sosyo-demografik sentetik özellikler.

Bilerek simüle edilecek kalite riskleri:

- Eksik segment
- Geçersiz tarih aralığı
- Aynı anda birden fazla aktif segment
- Müşteri durumuyla çelişen kapanış tarihi

## 2. Core Banking kaynağı

| Kaynak tablo | Grain | Business key | Beklenen yenilenme | Amaç |
|---|---|---|---|---|
| `src_account` | Hesap başına bir güncel kayıt | `account_id` | Günlük | Mevduat hesabı ana verisi |
| `src_daily_account_balance` | Hesap-gün-para birimi | `account_id + balance_date + currency_code` | Günlük T+1 | Gün sonu bakiye |
| `src_account_branch_history` | Hesap-şube geçerlilik dönemi | `account_id + valid_from` | Günlük | Hesabın tarihsel servis şubesi |

Temel alanlar: müşteri, ürün, şube, açılış/kapanış tarihi, hesap durumu, para birimi, kullanılabilir ve defter bakiyesi.

Kalite riskleri:

- Var olmayan müşteriye bağlı hesap
- Açılış tarihinden önce bakiye
- Kapalı hesapta kapanış sonrasında hareket
- Aynı hesap-gün için yinelenen bakiye
- Para birimi ile bakiye kaydı uyumsuzluğu

## 3. Loan Origination and Servicing kaynağı

| Kaynak tablo | Grain | Business key | Beklenen yenilenme | Amaç |
|---|---|---|---|---|
| `src_loan` | Kullandırılmış kredi başına bir kayıt | `loan_id` | Günlük | Kredi sözleşme ve kullandırım bilgisi |
| `src_loan_installment` | Kredi-taksit | `loan_id + installment_no` | Günlük | Vade planı |
| `src_loan_payment` | Tahsilat olayı | `payment_id` | Günlük | Toplam tahsilat ve ödeme kanalı |
| `src_loan_payment_allocation` | Ödeme-taksit dağıtım satırı | `payment_id + allocation_seq` | Günlük | Tahsilatın anapara/faiz/ücret ve taksit dağılımı |
| `src_loan_status_event` | Kredi durum değişikliği | `loan_id + event_timestamp + event_type` | Günlük | Yeniden yapılandırma, kapanış, write-off gibi olaylar |

Temel alanlar: ürün, müşteri, kullandırım tarihi, vade, oran, para birimi, planlanan ve gerçekleşen ödeme, durum olayı.

Kalite riskleri:

- Kullandırım öncesi taksit veya ödeme
- Yinelenen taksit numarası
- Negatif tahsilat veya reversal'ın yanlış işaretlenmesi
- Ödeme toplamı ile dağıtım satırları toplamının eşleşmemesi
- Ödeme toplamının kalan anaparayı mantıksız aşması
- Kapanmış krediye yeni taksit eklenmesi

## 4. Payment/Transaction kaynağı

| Kaynak tablo | Grain | Business key | Beklenen yenilenme | Amaç |
|---|---|---|---|---|
| `src_transaction` | Finansal işlem olayı | `transaction_id` | Gün içi veya günlük | Müşteri işlem aktivitesi ve kanal analizi |

Temel alanlar: hesap, müşteri, zaman damgası, işlem türü, kanal, durum, para birimi, tutar, debit/credit yönü, reversal referansı ve karşı taraf tipi.

Kalite riskleri:

- Yinelenen işlem kimliği
- Başarılı işlemde eksik hesap veya tutar
- Reversal kaydında asıl işlemin bulunmaması
- Hesap para birimiyle uyumsuz tutar
- Gelecek tarihli zaman damgası

## 5. Master/Reference Data kaynağı

| Kaynak tablo | Grain | Business key | Beklenen yenilenme | Amaç |
|---|---|---|---|---|
| `src_product` | Ürün ve geçerlilik dönemi | `product_code + valid_from` | Gerektikçe | Ürün hiyerarşisi ve sınıfları |
| `src_branch` | Şube ve geçerlilik dönemi | `branch_code + valid_from` | Gerektikçe | Bölge ve şube tarihçesi |
| `src_channel` | Kanal-geçerlilik dönemi | `channel_code + valid_from` | Gerektikçe | Dijital/fiziksel kanal sınıfı tarihçesi |
| `src_transaction_type` | İşlem türü-geçerlilik dönemi | `transaction_type_code + valid_from` | Gerektikçe | Finansal/teknik ve KPI uygunluk sınıfları |
| `src_currency` | Para birimi | `currency_code` | Gerektikçe | ISO para birimi referansı |

Kalite riskleri:

- Çakışan geçerlilik tarihleri
- Tanımsız ürün/şube/kanal kodu
- Hiyerarşide yetim üst kategori
- Dijital kanal sınıfının eksik olması

## 6. Resmî dış kaynaklar

| Kaynak tablo | Grain | Doğal anahtar | Beklenen yenilenme | Amaç |
|---|---|---|---|---|
| `src_fx_rate` | Tarih-para birimi-kur tipi | `rate_date + currency_code + rate_type_code` | İş günü | TRY eşdeğer hesaplama |
| `src_macro_indicator` | Gösterge-tarih-revizyon | `indicator_code + observation_date + revision_number` | Seriye bağlı | Ekonomik bağlam |
| `src_sector_benchmark` | Gösterge-dönem-revizyon | `indicator_code + observation_date + revision_number` | Aylık/çeyreklik | Sektör eğilim karşılaştırması |

Kalite riskleri:

- Tatil gününde kur eksikliği
- Seri revizyonu
- Sıklık ve dönem etiketinin yanlış yorumlanması
- Yüzde, oran ve parasal birimlerin karıştırılması

## Kaynaklar arası anahtar stratejisi

- `customer_id`, `account_id`, `loan_id` ve `transaction_id` kaynak business key olarak korunur.
- Veri ambarında bu alanların yerine teknik ilişkiler için surrogate key kullanılır.
- Kaynak business key'ler lineage ve mutabakat amacıyla fact/dimension tablolarında korunur.
- Kaynak sistem adı her raw kayıtta metadata olarak tutulur.

## Day 2 kesinleşen kararları

1. **Müşteri segmenti:** MVP'de bir müşterinin aynı anda yalnızca bir aktif segmenti olabilir. Segment dönemleri çakışamaz.
2. **Hesap şubesi:** Hesabın servis şubesi değişebilir. `src_account_branch_history` geçerlilik tarihleriyle bu değişimi korur.
3. **İşlem müşteri anahtarı:** Müşteri tarafından başlatılan işlemlerde hem `customer_id` hem `account_id` zorunludur. Sistem hareketlerinde müşteri boş olabilir; hesap veya teknik hesap referansı korunur.
4. **Kredi snapshot'ı:** Gecikme ve bakiye operasyonel olarak günlük hesaplanabilir; yönetim veri ambarında ay sonu kredi snapshot'ı kullanılır.
5. **Tatil günü döviz kuru:** Aynı gün kur yoksa son geçerli iş günü kuru kullanılır. Hem `rate_date` hem de `used_rate_date` saklanır.
6. **Reversal:** Orijinal finansal işlem silinmez. Ters işlem ayrı olaydır ve `original_transaction_id` ile bağlanır.
7. **Kredi tahsilatı:** Ödeme olayı ile taksit/anapara/faiz dağıtımı ayrıdır. Ödeme toplamı, dağıtım satırlarıyla mutabık olmalıdır.

## Kaynaklar arası olay eşleştirmesi

- Kredi tahsilatı bir hesap hareketi ürettiyse `src_loan_payment.source_transaction_id`, `src_transaction.transaction_id` değerine bağlanabilir.
- Bu bağlantı aynı ekonomik olayın işlem hacmi ve kredi tahsilatı raporlarında izlenmesini sağlar; kayıtların birbirinin yerine geçmesini sağlamaz.
- Kaynak sistem anahtarları hiçbir zaman veri ambarı surrogate key'i olarak kullanılmaz.
