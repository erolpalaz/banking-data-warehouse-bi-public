# Sentetik Veri Üretim Senaryo Sözleşmesi

Amaç, gerçek müşteri verisi kullanmadan geçmiş bir rapor gününde hangi bilgilerin bilinebildiğini sınamaktır. Gün 2'de dokuz müşteri, hesap ve referans kaynağı üretildi. Gün 3 bu temele 400 kredi ile 12.000 işlem ekledi. Kaynak düzeyindeki mutabakat sonuçları aşağıda yer alır.

## Gün 2 üretim ve doğrulama yöntemi

`metadata/synthetic_scenarios.yml` dosyasındaki 104729 tohumu, 1.000 müşteri, 1.500 hesap ve iki uç dahil 1 Ocak–30 Haziran 2025 aralığı kullanılır. Hacimler dönem sonundaki benzersiz varlık sayılarıdır. Yerel rastgele sayı üreteci her çalışmada aynı tohumdan başlar. Müşteri ve hesaplar yalnızca `SYN-` önekli kimlikler taşır. Satır sırası, UTF-8 kodlaması, JSON anahtar sırası ve LF satır sonları sabittir.

- İstanbul takviminde hafta sonları dahil her gün kapanış görüntüsü alınır. Müşteri edinim gününde, hesap ise açılış gününde görünür. Hesap sahibinin ediniminden önce açılamaz. Kapanış gününe kadar `closed_at` boştur. Kapanış günü durum `CLOSED` olur ve hesap sonraki görüntülerde saklanır.
- Segment ve servis şubesi dönemleri `[valid_from, valid_to)` kuralını izler. Değişim günü yeni dönem başlar ve eski dönem o gün biter. Önceki günlerin görüntülerinde bitiş tarihi boş kalır. Segment kapsaması edinimde başlar. Şube kapsaması açılışta başlar ve kapanış gününde biter. Her günlük tarihçe, o güne dek bilinen eski dönemleri de içerir.
- Ürün, şube, kanal, işlem türü ve para birimi katalogları yalnızca başlangıç gününde yazılır. Ürün ve şube kodları kurgusaldır. Kanal örnekleri bazı tasarım belgelerinde MOB/WEB olarak geçer. Burada senaryo sözleşmesindeki MOBILE/INTERNET kullanılır ve yalnız bu iki kanal dijital sayılır. Para birimi kodları ve ISO sayısal karşılıkları katalog bilgisidir. Kur gözlemi üretilmez.
- Doğrulayıcı kayıttaki alanları, tipleri ve birleşik anahtarı kaynak sözleşmesinden okur. Dosya listesini takvimden çıkarır. Satır, byte ve özet kontrolünden sonra aynı gündeki referansları, dönem sürekliliğini ve iki ardışık gün arasında geçmişin korunmasını sınar. İçerik hata testleri bozuk satıra göre manifesti yeniden hesaplar.
- Üretim yeni bir klasör gerektirir. Yazım kesilirse eksik klasörde başarı manifesti bulunmaz. Tekrar deneme için yeni bir klasör kullanılır.

Hedef koşuların her birinde dört günlük kaynak sırasıyla 93.738 müşteri, 102.584 segment dönemi, 68.751 hesap ve 78.429 şube dönemi satırı içerdi. Başlangıçta 2 ürün, 3 şube, 5 kanal, 2 işlem türü ve 3 para birimi yazıldı. Son görüntüde 199 segment değişimi, 365 şube değişimi ve 209 kapanış vardı. Günlük tekrarlar bu toplamları büyütür.

SYN-001 ve SYN-002 için gerekli kaynak değişimleri üretildi. SYN-013 kapsamındaki örtüşme, bozulmuş test kopyasında yakalandı. Ambar SCD Type 2 dönüşümü, fact anahtar seçimi, karantina ve mart yayın kararları henüz uygulanmadı.

Üretim sırası: referans kodlar → müşteri/segment → hesap/şube → kredi/taksit → ödeme/dağıtım → işlem/reversal → bakiye ve aylık snapshot. Her tablo kendi business key'iyle benzersiz, tüm ödemeler allocation ile eşit, tüm tarihsel aralıklar çakışmasız olacaktır. Sağlıklı baz fixture değiştirilmeyecek; her hata ayrı kopya/run üzerinde uygulanacak. Koşular seed, generator sürümü, satır sayısı ve beklenen kural/gate sonucu ile kaydedilecektir.

Önemli ayrım: Resmî TCMB/BDDK/TBB verisi ayrı bir gerçek referans beslemesidir; sentetik kur veya makro değer üretildiğinde bunlara “resmî” etiketi verilmez. Resmî seri kullanımı mümkün değilse test fixture'ı açıkça `synthetic_reference_fixture` olarak işaretlenir ve dış karşılaştırma iddiası yapılmaz.

## Gün 3 kredi ve işlem kaynakları

Üretim ve doğrulama komutları önce Gün 2 dosyalarını kontrol eder. Manifest kullanılan Gün 2 manifestinin SHA-256 özetini içerir. Gün 3 başlangıç gününde iki tam katalog verir. Ürün kataloğuna ihtiyaç kredisi, işlem türlerine sistem ücreti eklenir. Birleştirmede bu iki katalog için Gün 3 sürümü kullanılır. Diğer referanslar Gün 2'den gelir.

- **Kredi ve takvim.** Kredi, müşteri ediniminden itibaren örnek hesabın açık olduğu bir günde kullandırılır. Kullandırım şubesi o tarihteki şube döneminden alınır. Kredi her gün kapanış durumuyla görüntülenir. Tam taksit planı yalnız kullandırım gününde teslim edilir. İlk vade bir ay sonradır. Taksitler kullandırım gün numarasını izler, kısa aylarda ayın son gününe düşer. Gelecek vade, sözleşme imzalandığında bilinir. Ödeme ve terkin ancak gerçekleştiği gün görünür.
- **Para ve ödeme.** Taksit anaparaları tam kuruş olarak bölünür ve kalan kuruşlar ilk taksitlere dağıtılır. Sentetik faiz, taksit anaparasının yüzde birinden tam kuruşa aşağı yuvarlanır ve en az bir kuruştur. Kaynak JSON sayılarını iki ondalıkla yazar, doğrulayıcı tutarları `Decimal` ile okur. Kısmi ödeme, iki taksiti tek ödemede kapatma ve tam ödeme örnekleri vardır. İsteğe bağlı ödeme–işlem bağlantısı bu sürümde boştur.
- **Olaylar.** Ödeme, dağıtım, durum ve işlem dosyaları yalnız o günün olaylarını içerir. Olay olmayan günün dosyası boştur. Kullandırım, kapanış ve terkin olayları günlük kredi durumuyla karşılaştırılır. Kapanışta kalan anapara sıfırdır. Terkin yalnız o anda kalan anaparayı düşürür. İşlemler hesabın açık dönemine aittir. Ters işlem daha sonra, aynı hesap, para birimi ve tutarla, karşı yönde kaydedilir.
- **Senaryo kanıtı.** İlk kredinin ilk taksiti kısmen ödendi. Ödenmemiş kısım 31 Mart'ta 58, 31 Mayıs'ta 119 gün gecikmişti (SYN-004). İkinci kredi iki ay sonu arasında terkin edildi (SYN-005). Baz üretimde 535 ters işlem, 923 sistem ücreti ve 875 başarısız müşteri işlemi bulunur (SYN-006/007). Bunlar kaynak olaylarıdır. PAR/NPL oranları, KPI dışlama sonuçları ve mart yayın kararları ölçülmedi.

Hedef üretimde dönem sonu anapara, kullandırım eksi anapara tahsilatı eksi terkin ile eşleşti. Kaynaklar özgün para biriminde doğrulandı.

| Para birimi | Kullandırım | Anapara tahsilatı | Terkin | 30 Haziran kalan |
|---|---:|---:|---:|---:|
| TRY | 8.024.923,95 | 771.586,61 | 97.964,11 | 7.155.373,23 |
| EUR | 6.064.226,55 | 472.937,19 | 119.212,18 | 5.472.077,18 |
| USD | 6.129.943,26 | 568.279,14 | 28.404,91 | 5.533.259,21 |

İçerik testlerinde bozuk satırın dosya özeti yeniden hesaplanır. Ödeme-dağıtım farkı (0,02), aşırı tahsilat, hatalı takvim, yanlış terkin, kapalı hesap hareketi ve asıl işlemi bulunmayan ters kayıt böylece ilgili iş kuralında yakalanır.

## Daha sonraki aşamaların kabul örnekleri

1. SYN-004: Aynı kısmi ödenmiş taksit ay sonlarında 29/30/90 gün sınırlarını geçer; PAR30/NPL bayrakları ve bakiye ağırlıklı oranlar beklenen şekilde değişir.
2. SYN-006: Orijinal ve reversal iki fact olayıdır; cutoff sonrası reversal, önceki yayımlanmış martı auditli restatement gerektirir.
3. SYN-012: 0,02 tutar farkı 0,01 toleransı aşar; LOA-008 ve REC-005 başarısız, kredi alanı yayını engellenir.
4. SYN-014: Beş takvim gününden eski kur kullanılmaz; ilgili parasal mart yayınlanmaz.
5. SYN-017: Raw kayıt staging'de kaybolursa REC-001 başarısızdır; yüksek DQ skoru bunu maskeleyemez.

Ölçüm: kritik fault senaryolarında beklenen kuralın yakalama oranı %100, sağlıklı fixture'da yanlış blok sayısı 0 hedeflenir. Bu sonuçlar **henüz ölçülmedi**; kod ve veri üretimi sonrası raporlanacaktır.
