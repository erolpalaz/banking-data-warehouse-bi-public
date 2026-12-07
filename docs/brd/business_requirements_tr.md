# Business Requirement Document — BRD

## 1. Belgenin amacı

Bu belge, Bankacılık Veri Ambarı, Veri Kalitesi ve Yönetici BI Platformunun iş gereksinimlerini tanımlar. Teknik çözüm, burada belirtilen karar ihtiyaçlarını desteklemek zorundadır.

## 2. İş gereksinimleri

| ID | Gereksinim | Öncelik | Kabul kanıtı |
|---|---|---:|---|
| BR-001 | Yönetim mevduat, kredi ve müşteri aktivitesi KPI'larını ortak tanımlarla izleyebilmelidir. | Must | Onaylı KPI kataloğu ile eşleşen dashboard ölçüleri |
| BR-002 | KPI'lar tarih, ürün, müşteri segmenti, şube ve uygun olduğunda kanal bazında filtrelenebilmelidir. | Must | Boyut filtreleriyle tutarlı sonuç |
| BR-003 | Her yönetim KPI'ı kaynak tablo ve dönüşüm kuralına kadar izlenebilmelidir. | Must | KPI-to-source lineage kaydı |
| BR-004 | TRY dışı bakiyeler aynı tarihli onaylı kurla TRY eşdeğerine dönüştürülmelidir. | Must | Kur eksikliği testi ve tekrar hesaplama sonucu |
| BR-005 | Kaynak ve hedef kayıt sayıları ile kritik parasal toplamlar mutabakat kontrollerinden geçmelidir. | Must | Otomatik reconciliation çıktısı |
| BR-006 | Kritik kalite kuralı başarısız olduğunda etkilenen yönetici martı yayımlanmamalıdır. | Must | Başarısız test senaryosunda pipeline gate kanıtı |
| BR-007 | Veri kalite sorumlusu başarısız kuralı, etkilenen kayıtları ve çözüm durumunu görebilmelidir. | Must | DQ martı ve kalite dashboardu |
| BR-008 | Risk kullanıcısı PAR30 ve NPL sonuçlarını ürün, segment ve şubeye göre inceleyebilmelidir. | Must | Drill-down ve doğrulama sorgusu |
| BR-009 | Kanal yöneticisi dijital işlem payını zaman ve müşteri segmentine göre izleyebilmelidir. | Should | Dashboard kanal analizi |
| BR-010 | Veri üretim ve yükleme süreçleri aynı seed ile yeniden üretilebilir olmalıdır. | Must | İki çalışma arasında deterministik kontrol |
| BR-011 | Teknik olmayan kullanıcı KPI tanımını, sahibini, yenilenme sıklığını ve sınırlılığını görebilmelidir. | Must | Veri sözlüğü/metadata görünümü |
| BR-012 | Resmî sektör verisi ile sentetik banka verisi açıkça ayrıştırılmalıdır. | Must | Kaynak etiketi ve veri sınıfı alanı |

## 3. Fonksiyonel gereksinimler

| ID | Fonksiyon |
|---|---|
| FR-001 | Sentetik kaynak dosyalarını veya tablolarını raw katmana yükleme |
| FR-002 | Veri tiplerini, tarihleri, kodları ve anahtarları staging katmanında standartlaştırma |
| FR-003 | Müşteri, hesap, kredi, ürün, şube, kanal, para birimi ve tarih boyutlarını oluşturma |
| FR-004 | Günlük bakiye, kredi snapshot, işlem ve kredi ödeme fact tablolarını oluşturma |
| FR-005 | Yönetici, portföy kalite, kanal ve veri kalite martlarını üretme |
| FR-006 | Kritik veri kalite ve mutabakat kontrollerini çalıştırma |
| FR-007 | Başarısız kayıtları kontrollü hata/karantina alanına yönlendirme |
| FR-008 | Power BI veri modelini ve DAX ölçülerini onaylı KPI tanımlarına göre üretme |

## 4. Fonksiyonel olmayan gereksinimler

| ID | Gereksinim |
|---|---|
| NFR-001 | Kaynak kod modüler ve test edilebilir olmalıdır. |
| NFR-002 | Parola ve API anahtarı kaynak koda yazılmamalıdır. |
| NFR-003 | Ortam bağımlılıkları `.env.example` ve kurulum dokümanıyla açıklanmalıdır. |
| NFR-004 | Tekrar çalıştırılan yüklemeler aynı veriyi çoğaltmamalıdır; idempotent tasarım hedeflenmelidir. |
| NFR-005 | Kritik dönüşümler otomatik testlerle korunmalıdır. |
| NFR-006 | Sentetik veri hacmi yapılandırma üzerinden küçültülüp büyütülebilmelidir. |
| NFR-007 | Teknik terimlerin ana İngilizce karşılıkları dokümantasyonda kullanılmalıdır. |

## 5. İş kuralları

- Yönetim raporlarının ana para birimi TRY'dir.
- Kur dönüşümünde işlem/bakiye tarihine ait onaylı günlük kur kullanılır.
- Geçersiz veya eksik kur bulunan yabancı para kaydı kritik hata olarak işaretlenir.
- İptal/reversal durumundaki işlemler işlem hacmi KPI'larına dahil edilmez.
- PAR30, gecikme günü 30 veya daha yüksek olan kredi bakiyelerini kapsar.
- NPL, bu proje için gecikme günü 90 veya daha yüksek olan kredi bakiyesi olarak tanımlanır.
- Write-off edilmiş krediler aktif brüt kredi bakiyesinden ayrı raporlanır.
- Aktif müşteri, seçilen tarih dahil geriye dönük 30 günde en az bir başarılı ve müşteri tarafından başlatılmış finansal işlemi bulunan müşteridir.
- Kritik veri kalite hatası toplam kalite skoru yüksek görünse bile yayımlamayı durdurur.

## 6. Varsayımlar

- Sentetik banka yalnızca perakende müşterilere hizmet vermektedir.
- Tarihsel dönem varsayılan olarak 24 aydır.
- Gün sonu bakiyeleri kaynak sistem tarafından sağlanmaktadır.
- İşlem kayıtları başarılı, başarısız, iptal ve reversal durumlarını ayırt eder.
- Resmî sektör verilerinin sıklığı operasyonel veriden farklı olabilir.

## 7. UAT yaklaşımı

UAT senaryoları aşağıdaki kanıtları içerecektir:

1. Bilinen küçük örnek veriyle manuel KPI hesabı
2. Kaynak-hedef bakiye ve kayıt sayısı mutabakatı
3. Kritik bozuk kayıt eklendiğinde yayımlamanın durması
4. Dashboard filtresi sonrası SQL sorgusuyla aynı sonucun alınması
5. Aynı seed ile tekrar üretimde beklenen deterministik sonuç
