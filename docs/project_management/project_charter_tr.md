# Proje Charter'ı

| Alan | Değer |
|---|---|
| Proje | Bankacılık Veri Ambarı, Veri Kalitesi ve Yönetici BI Platformu |
| Sürüm | 0.1 — Onaylı başlangıç kapsamı |
| Tarih | 1 Eylül 2026 |
| Sektör | Türkiye perakende bankacılığı — kurgusal banka |
| Planlanan süre | 6 hafta |
| Veri sınıfı | Sentetik operasyonel veri + resmî toplulaştırılmış referans veri |
| Başlangıç referansı | Hafta 1 / Gün 4 onaylı kapsam *(güncel durum için bkz. `PROJECT_STATUS.md`)* |

## 1. Problem tanımı

Kurgusal bankanın müşteri, mevduat, kredi ve işlem verileri farklı operasyonel sistemlerde tutulmaktadır. İş birimleri aynı göstergeleri farklı filtre, tarih ve bakiye kurallarıyla hesaplayabilmektedir. Yönetim raporları manuel adımlar içermekte; kaynak-hedef mutabakatı, veri güncelliği ve hesaplama soy ağacı yeterince görünür değildir.

Bu durum aşağıdaki riskleri doğurur:

- Aynı KPI için birden fazla sonuç üretilmesi
- Hatalı veya eksik veriyle yönetim kararı verilmesi
- Raporlama süresinin uzaması
- Veri sorununun kaynağının geç bulunması
- Yeni analitik projelerin güvenilir veri temeli olmadan geliştirilmesi

## 2. Proje amacı

Sentetik bankacılık operasyon verilerini ve resmî referans göstergelerini kontrollü bir veri hattında birleştirmek; ortak KPI tanımları, otomatik kalite kontrolleri, veri sözlüğü ve Power BI yönetici ekranlarıyla tek ve izlenebilir analitik veri kaynağı oluşturmaktır.

## 3. Hedef kullanıcılar

| Kullanıcı | Temel karar ihtiyacı |
|---|---|
| Üst yönetim | Büyüme, portföy kalitesi ve kanal performansını birlikte izlemek |
| Bireysel bankacılık | Ürün ve müşteri segmenti performansını değerlendirmek |
| Kredi riski | Gecikme ve NPL yoğunlaşmasını belirlemek |
| Şube/kanal yönetimi | Şube ve kanal bazlı hacim ve müşteri aktivitesini karşılaştırmak |
| BI analisti | Ortak, test edilmiş ve yeniden kullanılabilir veri martlarına erişmek |
| Veri kalite sorumlusu | Hatalı kayıtları, kuralı ve veri sahibini izlemek |

## 4. Yönetim kararları

1. Mevduat ve kredi büyümesini hangi ürün, segment ve şubeler taşıyor?
2. Portföy bozulması hangi müşteri ve ürün gruplarında yoğunlaşıyor?
3. Aktif müşteri ve dijital kanal kullanımı nasıl değişiyor?
4. Kaynak veriler ile raporlanan bakiyeler mutabık mı?
5. Hangi veri kalite hataları rapor yayımlanmasını durdurmalıdır?

## 5. Kapsam

### Kapsam içinde

- Perakende müşteri ve segment bilgileri
- Mevduat hesapları ve günlük bakiyeler
- Bireysel krediler, taksitler ve ödemeler
- Finansal işlemler ve kanal bilgisi
- Şube, ürün, para birimi ve takvim referansları
- TRY, USD ve EUR için TRY eşdeğer raporlama yaklaşımı
- TCMB/BDDK/TBB düzeyi resmî referans verileri
- Veri kalitesi, mutabakat, metadata ve Power BI raporlaması

### Kapsam dışında

- Gerçek müşteri veya banka içi veri
- Ticari/kurumsal bankacılık
- Genel muhasebe ve tam kârlılık sistemi
- IFRS 9/ECL ve sermaye yeterliliği
- Kredi başvuru skoru ve otomatik tahsis
- Fraud/AML modeli ve gerçek vaka yönetimi
- LGD, recovery ve tahsilat optimizasyonu
- Production seviyesinde bulut ve yüksek erişilebilirlik

## 6. Başarı ölçütleri

- Kritik kaynak-hedef mutabakatlarının tanımlı tolerans içinde geçmesi
- Kritik veri kalite hatası varken yönetici martının yayımlanmaması
- Bilerek enjekte edilen bozuk kayıtların en az %95'inin tespit edilmesi
- Yönetim KPI'larının veri sözlüğü ve dönüşüm adımlarına kadar izlenebilmesi
- Temiz ortam kurulumunun belgelenmiş komutlarla tekrar edilebilmesi
- Dashboard metriklerinin onaylı KPI kataloğuyla birebir eşleşmesi

## 7. Temel kısıtlar

- Müşteri ve işlem düzeyi açık gerçek banka verisi bulunmamaktadır.
- Sektör benchmarkları müşteri düzeyi sentetik veriyle doğrudan karşılaştırılabilir olmayabilir.
- Power BI geliştirme ve görsel performans yerel bilgisayar kapasitesine bağlıdır.
- Altı haftalık süre nedeniyle üretim bankacılığına ait tüm kontroller uygulanamaz.

## 8. Ana riskler ve önlemler

| Risk | Etki | Önlem |
|---|---|---|
| Araç kapsamının aşırı büyümesi | MVP'nin tamamlanmaması | Airflow ve ileri bileşenler MVP sonrasına alınır |
| Gerçekçi görünmeyen sentetik veri | İş bulgularının zayıflaması | Açık iş kuralları ve kontrollü senaryolar kullanılır |
| KPI belirsizliği | Tutarsız raporlama | Kod öncesinde KPI kataloğu onaylanır |
| Yüksek veri hacmi | Yerel çalışma sorunları | Hacim parametreli ve kademeli üretilir |
| Veri sızıntısı izlenimi | Portföy güvenilirliğinin düşmesi | Sentetik veri etiketi tüm çıktılarda görünür tutulur |

## 9. Proje yönetimi

- Aynı anda yalnızca bu ana proje aktiftir.
- Kapsam değişiklikleri backlog'a alınır; mevcut sprint içine otomatik eklenmez.
- Her aşama teslimat ve kabul kriteriyle kapanır.
- Teknik sonuçlar gerçek ölçüm olmadan CV metriği olarak yazılmaz.
- Haftalık kapanışta Türkçe ve İngilizce kısa anlatım güncellenir.

## 10. Proje tamamlanma tanımı

Proje ancak aşağıdaki parçaların birlikte çalışması halinde tamamlanmış sayılır:

1. Onaylı iş gereksinimleri ve KPI kataloğu
2. Parametreli sentetik veri üretimi
3. Tekrarlanabilir raw/staging yüklemesi
4. Fact/dimension veri ambarı ve yönetici martları
5. Otomatik kalite ve mutabakat kontrolleri
6. Power BI yönetici ve kalite ekranları
7. Test, veri sözlüğü, mimari ve metodoloji belgeleri
8. Kurulum kılavuzu, İngilizce README ve proje anlatımı
