# Kapsam, Varsayımlar ve Sınırlılıklar

## Veri sınıflandırması

| Veri grubu | Sınıf | Kullanım |
|---|---|---|
| Müşteri, hesap, kredi, ödeme, işlem | Sentetik | Veri ambarı ve analitik senaryolar |
| Kur ve makro göstergeler | Resmî toplulaştırılmış | TRY dönüşümü ve ekonomik bağlam |
| Bankacılık sektör göstergeleri | Resmî toplulaştırılmış | Sektör benchmarkı |
| Gerçek kişisel/müşteri verisi | Kullanılmayacak | Kapsam dışı |

## Sentetik banka kapsamı

- Yalnızca perakende müşteriler
- Bireysel mevduat hesapları
- İhtiyaç, taşıt ve konut gibi sınırlı bireysel kredi ürünleri
- Mobil, internet, ATM, şube ve POS gibi işlem kanalları
- TRY, USD ve EUR para birimleri
- Varsayılan 24 aylık tarihçe
- Varsayılan 25.000 müşteri ve yaklaşık 1.000.000 işlem

Hacim ve tarih aralığı kod içine gömülmeyecek; yapılandırma üzerinden değiştirilecektir.

## Modelleme varsayımları

- Kaynak sistemlerin her biri kendi business key'ini üretir.
- Veri ambarı surrogate key kullanır.
- Müşteri segmenti, şube ve ürün özellikleri tarihsel değişebilir.
- Günlük hesap bakiyesi stok verisidir; işlem verisi akış verisidir.
- Kredi portföyü ay sonu snapshot ile raporlanır.
- Kredi gecikmesi taksit vade ve ödeme hareketlerinden türetilebilir; snapshot içinde sonuç alanı olarak saklanabilir.
- TRY dışı parasal değerler kaynak para biriminde ve TRY eşdeğeriyle korunur.

## KPI sınırlılıkları

- Sentetik banka sonuçları gerçek bir bankanın performansını temsil etmez.
- Resmî sektör toplamları sentetik bankayla büyüklük olarak doğrudan kıyaslanmayacaktır; eğilim veya oran bağlamında kullanılacaktır.
- NPL için kullanılan 90+ gün tanımı proje varsayımıdır; düzenleyici sınıflandırmanın tamamını temsil etmez.
- Aktif müşteri tanımı kurumdan kuruma değişebilir; bu projede 30 günlük finansal işlem yaklaşımı kullanılır.
- Tam gelir-gider ve genel muhasebe verisi bulunmadığı için net faiz marjı ve ROE gibi kârlılık KPI'ları MVP kapsamında değildir.

## Gizlilik yaklaşımı

- Gerçek kişi adı, T.C. kimlik numarası, telefon veya adres kullanılmaz.
- Sentetik kayıtlarda dahi analitik ihtiyaç dışında doğrudan tanımlayıcı alan üretilmez.
- Müşteri anahtarları anlamsız sentetik kimliklerdir.
- Dokümanlarda verinin sentetik olduğu görünür biçimde belirtilir.

## Teknik sınırlılıklar

- Yerel PostgreSQL ve Power BI ortamı üretim bankası ölçeğini temsil etmez.
- Yüksek erişilebilirlik, felaket kurtarma ve kurumsal kimlik yönetimi uygulanmayacaktır.
- Airflow yalnızca çekirdek veri hattı çalıştıktan sonra eklenecektir.
- Spark/Kafka gibi dağıtık bileşenler birinci projenin MVP gereksinimi değildir.

## Değişiklik kontrolü

Kapsama yeni bir domain veya KPI eklemek için aşağıdakiler gereklidir:

1. Desteklediği yönetim kararı
2. Gerekli kaynak veri
3. Veri kalite ve test etkisi
4. Takvim etkisi
5. Mevcut MVP tamamlanma riskine etkisi

Bu bilgiler olmadan yeni özellik aktif sprint kapsamına alınmaz.
