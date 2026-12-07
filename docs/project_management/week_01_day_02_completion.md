# Hafta 1 / Gün 2 Tamamlama Raporu

## Günün amacı

Bankacılık verilerinin hangi operasyonel kaynaklardan geleceğini, her kaynak tablosundaki bir satırın neyi temsil ettiğini, kayıtların nasıl tekilleştirileceğini ve temel iş varlıklarının nasıl ilişkilendirileceğini belirlemek.

## Yapılan çalışmalar

### 1. Altı kaynak alanı tanımlandı

| Kaynak alanı | Sağladığı veri |
|---|---|
| CRM/KYC | Müşteri ve segment tarihçesi |
| Core Banking | Hesap, günlük bakiye ve hesap-şube tarihçesi |
| Loan Origination/Servicing | Kredi, taksit, ödeme, ödeme dağıtımı ve durum olayları |
| Payment/Transaction | Müşteri ve sistem finansal işlem olayları |
| Master/Reference Data | Ürün, şube, kanal ve para birimi tanımları |
| Resmî dış kaynaklar | Kur, makro gösterge ve sektör benchmarkı |

Bu ayrım, gerçek bankalarda verinin tek bir tabloda bulunmadığını göstermektedir. Veri ambarının görevi bu sistemleri ortak anahtar ve iş kurallarıyla birleştirmektir.

### 2. Her kaynak tablonun grain'i belirlendi

**Grain**, tablodaki bir satırın tam olarak neyi temsil ettiğidir. Grain tanımlanmadan tablo tasarlamak; mükerrer toplam, yanlış oran ve hatalı join riskine yol açar.

Önemli örnekler:

- `src_customer`: bir müşteri
- `src_daily_account_balance`: bir hesap + bir tarih + bir para birimi
- `src_loan_installment`: bir kredi + bir taksit numarası
- `src_loan_payment`: bir ödeme olayı
- `src_loan_payment_allocation`: bir ödemenin bir taksite yapılan dağıtım satırı
- `src_transaction`: bir finansal işlem olayı

### 3. Business key'ler belirlendi

Kaynak sistemin bir kaydı benzersiz tanımlamak için kullandığı alan business key'dir.

Örnekler:

- Müşteri: `customer_id`
- Hesap: `account_id`
- Kredi: `loan_id`
- Taksit: `loan_id + installment_no`
- İşlem: `transaction_id`
- Ödeme dağıtımı: `payment_id + allocation_seq`

Bu anahtarlar kaynaktan rapora izlenebilirlik için korunacak; veri ambarındaki teknik ilişkiler Day 3'te tanımlanacak surrogate key'lerle kurulacaktır.

### 4. Kavramsal ilişkiler doğrulandı

- Bir müşteri birden fazla hesap ve krediye sahip olabilir.
- Bir hesap birden fazla günlük bakiye ve finansal işlem içerir.
- Bir kredi birden fazla taksite ve ödeme olayına sahiptir.
- Bir ödeme birden fazla takside veya ödeme bileşenine dağıtılabilir.
- Bir işlem kanal, ürün, şube ve para birimi referanslarıyla zenginleştirilir.
- Tarihsel segment ve hesap-şube değişimleri geçerlilik dönemleriyle korunur.

### 5. Kritik modelleme kararları kapatıldı

| Karar | Seçim | Teknik gerekçe |
|---|---|---|
| Aktif segment | Aynı anda tek aktif segment | Çakışan segment raporlamasını önler |
| Hesap şubesi | Tarihsel ilişki | Eski raporların güncel şubeyle bozulmasını önler |
| Sistem işlemi | Müşteri anahtarı boş olabilir | Müşterisiz teknik hareketleri kaybetmez |
| Kredi snapshot | Ay sonu yönetim fact'i | Stok ölçüsünü dönemler arasında doğru karşılaştırır |
| Tatil günü FX | Son geçerli iş günü kuru | Kur eksikliğinde tutarlı dönüşüm sağlar |
| Reversal | Orijinal + ters olay | Audit izini ve mutabakatı korur |
| Kredi ödemesi | Ödeme ve dağıtım ayrı | Bir ödemenin birden fazla takside dağılmasını destekler |

### 6. KPI kaynak kapsamı kontrol edildi

İlk 10 KPI'ın tamamı en az bir onaylı kaynak veri setine kadar izlenmiştir. Bu kontrol, dashboard aşamasında gerekli verinin bulunmaması riskini azaltır.

## Bilerek henüz yapılmayanlar

- Fact ve dimension tablolarının nihai grain'i
- Surrogate key üretimi
- Slowly Changing Dimension tipleri
- Yıldız şemalar
- Fiziksel PostgreSQL DDL'i
- Sentetik veri üretim kodu

Bunlar Day 2'nin değil, sırasıyla Day 3 ve sonraki aşamaların kapsamıdır. Kodun ertelenmesi eksiklik değil; yanlış veri modelini kodlamayı önleyen proje kontrolüdür.

## Day 2 kabul kriterleri

| Kriter | Durum | Kanıt |
|---|---|---|
| Kaynakların amacı, grain'i, anahtarı ve yenilenmesi tanımlı | Geçti | Kaynak sistem envanteri |
| İş varlıkları ve cardinality ilişkileri açık | Geçti | Kavramsal veri modeli |
| Tarihsel takip gereksinimleri kayıtlı | Geçti | Segment ve hesap-şube tarihçesi |
| On KPI kaynaklara izlenebilir | Geçti | KPI-to-source coverage matrisi |
| Açık Day 2 kararı kalmadı | Geçti | Kesinleşen kararlar listesi |

## Sonuç

**Hafta 1 / Gün 2 tamamlanmıştır.** Sıradaki aşama, operasyonel kaynak modelini analitik fact ve dimension tablolarına dönüştürecek Hafta 1 / Gün 3 çalışmasıdır.
