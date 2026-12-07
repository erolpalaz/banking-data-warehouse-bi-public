# Kaynak–Hedef ve Finansal Mutabakat Çerçevesi

## 1. Amaç

Mutabakat, veri hattında kayıtların ve finansal tutarların kaybolmadığını, çoğalmadığını veya yanlış dönüştürülmediğini kanıtlar. Bir SQL sorgusunun çalışması veya dashboardun açılması mutabakat kanıtı değildir.

## 2. Katmanlar arası kontrol zinciri

| Geçiş | Temel kontrol |
|---|---|
| Source/Raw → Staging | `raw_count = accepted_count + quarantined_count` |
| Staging → Dimension/Fact | Grain sayısı, foreign key kapsamı ve parasal kontrol toplamları |
| Fact → Mart | KPI pay, payda, bakiye ve adet toplamları |
| Mart → Power BI | Golden dataset ve filtreli SQL/DAX karşılaştırması |

## 3. Kontrol toplamları

Her kritik veri seti için mümkün olduğunda aşağıdakiler saklanır:

- Kayıt sayısı
- Tekil business key sayısı
- Minimum/maksimum iş tarihi
- Para birimi bazında toplam tutar
- TRY eşdeğeri toplam tutar
- Null ve unknown key sayısı
- Kaynak/target hash toplamı veya deterministik kontrol hash'i

## 4. Temel denklemler

### Kayıt koruma

$$
raw\_count = accepted\_count + quarantined\_count
$$

### Kredi ödeme dağıtımı

Her `payment_id` için:

$$
payment\_total = \sum allocation\_principal + allocation\_interest + allocation\_fee
$$

### Aylık kredi roll-forward

Uygun olay kapsamı için:

$$
closing\_principal = opening\_principal + disbursements + capitalized\_amounts - principal\_payments - write\_offs
$$

### PAR30 ve NPL

$$
PAR30 = \frac{\sum outstanding\_principal\_try\;[days\_past\_due \geq 30]}{\sum active\_gross\_loan\_try}
$$

$$
NPL = \frac{\sum outstanding\_principal\_try\;[days\_past\_due \geq 90]}{\sum active\_gross\_loan\_try}
$$

Oranlar alt kırılım oranlarının ortalamasıyla hesaplanmaz.

## 5. Mutabakat kontrolleri

REC-002, tamamlanmış günlük bakiye yüklemelerinde tarih ve para birimi bazında staging ile fact arasındaki kayıt adedini, defter bakiyesini ve kullanılabilir bakiyeyi karşılaştırır. Adet eşit olmalıdır. İki tutar için de özgün para biriminde 0,01 dahil tolerans uygulanır. Aynı fact satırlarını yeniden kullanan kaynak revizyonları kendi snapshot'ları üzerinden değerlendirilir. Farklar `audit.account_balance_discrepancy` görünümünde raporlanır ve dbt testini başarısız kılar.

REC-003, tamamlanmış işlem yüklemelerinde staging ile fact arasındaki işlem adedini ve imzalı tutar toplamını İstanbul işlem günü, durum ve özgün para birimi bazında karşılaştırır. Debit tutarı negatif, credit tutarı pozitiftir. Adet tam eşit olmalıdır ve tutar için 0,01 sınırı dahildir. Kaynak revizyonunun yeniden kullandığı fact satırları da kapsama girer. `audit.transaction_discrepancy` görünümü iki taraftaki eksik grupları ve toleransı aşan farkları raporlar.

REC-004, ay sonu kredi anaparasını yüklemede sabitlenen kaynak revizyonlarından yeniden hesaplar. Kullandırılan anaparadan ödeme dağıtımlarının anapara bileşeni ve terkinler çıkarılır. TRY karşılığı, kredi başına kayıtlı kur tarihindeki MID referansıyla iki haneye yuvarlanır. `audit.loan_principal_discrepancy`, ay sonu ve özgün para birimi bazında adet, kaynak para birimi ve TRY toplam farklarını gösterir.

REC-006'nın KPI-001 dbt testi, uygun ay sonu fact satırlarını önce hesap bazında toplar. Ardından kaynak sistem ve ay sonu bazında hesap adedini ve TRY defter bakiyesi toplamını mevduat görünümüyle karşılaştırır. Adet tam eşit olmalı, tutar farkı `max(0,01, |beklenen| × 10⁻⁸)` sınırını aşmamalıdır. İki taraftaki eksik aylar ve NULL mart tutarı hata sayılır.

REC-006'nın KPI-002 dbt testi, kaynak sistem ve takvim ay sonu bazında aktif ve terkin edilmemiş benzersiz kredi adedini ve fact'teki TRY kalan anapara toplamını brüt kredi bakiyesi görünümüyle karşılaştırır. Adet tam eşit olmalıdır ve aynı TRY toleransı uygulanır. İki taraftaki eksik aylar, yinelenen mart satırları ve NULL mart tutarı hata sayılır.

KPI-003 dbt testi, kaynak sistem ve takvim ay sonu bazında kredi ve mevduat fact'lerinden TRY payı, TRY paydayı ve oranı yeniden hesaplar. İki tutara `money_try`, orana mutlak `10⁻⁸` toleransı uygulanır. Bileşenlerden biri eksikse veya mevduat sıfırsa oran NULL olmalıdır. Eksik, fazla ve yinelenen mart satırları ile beklenmeyen NULL veya dolu değerler fark olarak raporlanır.

KPI-004 dbt testi, kaynak sistem ve takvim ay sonu bazında aktif, terkin edilmemiş kredilerin TRY brüt bakiyesini ve en az 30 gün gecikmiş kredilerin TRY kalan anaparasını fact'ten toplar. İki tutara `money_try`, PAR30 oranına mutlak `10⁻⁸` toleransı uygulanır. Gecikmiş kredi yoksa pay sıfır, brüt bakiye sıfırsa oran NULL olmalıdır. Eksik, fazla veya yinelenen mart satırları, tutar ve oran farkları ve beklenmeyen NULL değerler raporlanır.

KPI-005 dbt testi, kaynak sistem ve takvim ay sonu bazında aktif, terkin edilmemiş kredilerin TRY brüt bakiyesini ve proje içi 90 gün gecikme eşiğine ulaşan kredilerin TRY kalan anaparasını fact'ten toplar. PAR30 ile aynı tutar ve oran toleransları uygulanır. Eşiğe ulaşan kredi yoksa pay sıfır, brüt bakiye sıfırsa oran NULL olmalıdır. Eksik, fazla veya yinelenen mart satırları, tutar ve oran farkları ve beklenmeyen NULL değerler raporlanır.

KPI-006 dbt testi, her kaynak sistemin ilk ve son işlem tarihi arasındaki İstanbul takvim günlerinde rapor günü dahil son 30 günün uygun işlemlerini fact'ten seçer. Ters işlemler aynı kaynaktaki orijinali ters işlem gününden itibaren hariç tutar. Müşteriler iş anahtarıyla tekilleştirilir. Kapsam içindeki günlerde uygun müşteri yoksa beklenen adet sıfırdır. Adet tam eşleşmeli ve her gün için tek satır bulunmalıdır.

KPI-007 dbt testi, kaynak sistem, İstanbul işlem günü ve varsa ters işlem günü bazında dijital, dijital olmayan ve toplam uygun işlem adetlerini fact'ten hesaplar. Dijital sınıf, işleme bağlanan kanal sürümünden alınır. Üç adet tam eşleşmeli ve her gün çifti için tek satır bulunmalıdır. Seçilen aralığın payı, kesim gününe kadar terslenmemiş dijital adet toplamının uygun adet toplamına bölünmesiyle hesaplanır. Payda sıfırsa sonuç NULL olur.

KPI-008 dbt testi, kaynak sistem ve bakiye türü bazında takvim ay sonundaki ve önceki takvim ay sonundaki TRY bakiyelerini mevduat ve kredi fact'lerinden hesaplar. İki aydan birinde gözlem varsa martta bir satır beklenir. Eksik bakiye NULL kalır. Yalnız terkin edilmiş veya aktif olmayan kredilerin gözlendiği ayda kredi bakiyesi sıfırdır. Bakiye eksikse değişim ve oran NULL olur. Önceki bakiye sıfırsa değişim hesaplanır ve oran NULL kalır. İki bakiye ve değişim için `money_try`, büyüme oranı için mutlak `10⁻⁸` toleransı uygulanır.

KPI-009 dbt testi, kaynak sistem, İstanbul işlem günü, varsa ters işlem günü, tarihsel kanal ve işlem durumu başına uygun işlem adedini ve brüt TRY tutarını işlem fact'inden yeniden hesaplar. Uygun işlem içermeyen gözlenmiş gruplarda iki ölçü de sıfırdır. Tutar, uygun işlemlerin fact üzerinde tek tek yuvarlanmış yönsüz TRY tutarlarının toplamıdır. Adet tam eşleşmeli, tutar farkı `money_try` sınırını aşmamalıdır. Her grup için bir mart satırı beklenir. Rapor aralığının bitiş gününde veya öncesinde terslenen işlemlerin katkısı rapor toplamından çıkarılır.

KPI-010 dbt testi, koşu ve veri seti başına değerlendirilen kural adedini, ağırlık toplamını ve ağırlıklı başarı skorunu kalite sonucu fact'inden hesaplar. Her kuralın başarı oranı değerlendirilen ve başarısız kayıt adetlerinden türetilir. Sıfır kayıtlı kurallar pay ve paydaya katkı yapmaz. Kararda engelleyici sonuç önceliklidir; diğer başarısızlıklar WARN üretir. Hiç kural değerlendirilmediyse adet ve ağırlık sıfır, skor ve karar NULL olur. Karar ve sıralı engelleyici kural listesi tam eşleşmelidir. Oran için `10⁻⁸` toleransı, 0–100 ölçeğindeki skorda `10⁻⁶` yüzde puana karşılık gelir.

| ID | Kontrol | Grain/kırılım | Tolerans | Başarısızlık sonucu |
|---|---|---|---|---|
| REC-001 | Raw = accepted + quarantine kayıt sayısı | Veri seti + run | Tam eşitlik | BLOCKED |
| REC-002 | Günlük bakiye kaynak/warehouse toplamı | Tarih + para birimi | `money_original` | İlgili bakiye martı BLOCKED |
| REC-003 | İşlem kaynak/warehouse adet ve imzalı tutar | Tarih + durum + para birimi | Count exact, money tolerance | İşlem/aktivite martı BLOCKED |
| REC-004 | Kredi snapshot anapara toplamı | Ay sonu + para birimi | `money_original` ve `money_try` | Kredi martı BLOCKED |
| REC-005 | Ödeme olayı = dağıtım satırları | Payment + para birimi | 0,01 kaynak birimi | Kredi/tahsilat martı BLOCKED |
| REC-006 | Fact → mart KPI değeri, payı ve paydası | Rapor günü veya ay sonu + KPI + kırılım | Adet tam eşit, tutar ve oran için `money_try`/`ratio_precision` | İlgili mart BLOCKED |
| REC-007 | Power BI measure = doğrulama SQL'i | Golden filtre seti | Ölçüye göre | Dashboard release BLOCKED |

## 6. Döviz dönüşüm mutabakatı

Her yabancı para satırında aşağıdakiler korunur:

- Kaynak para birimi tutarı
- Kur kodu ve kur türü
- İşlem/bakiye tarihi
- Gerçekte kullanılan kur tarihi
- Kullanılan `rate_to_try`
- Hesaplanan TRY tutarı

Kontrol:

$$
amount\_try \approx amount\_original \times rate\_to\_try
$$

Tatil günü fallback kullanıldıysa kur yaşı beş takvim gününü aşamaz; aşarsa ilgili parasal veri ürünü yayımlanmaz.

## 7. Reconciliation result alanları

`audit.reconciliation_result` en az şu alanları taşır:

- `reconciliation_id`
- `pipeline_run_id`
- `control_code`
- `source_dataset`
- `target_dataset`
- `breakdown_json`
- `source_value`
- `target_value`
- `absolute_difference`
- `relative_difference`
- `tolerance_profile`
- `status`
- `evaluated_at`

## 8. Tekrar çalıştırma davranışı

- Aynı `pipeline_run_id + control_code + breakdown` sonucu tekrar yazıldığında çoğalmamalıdır.
- Bir reprocess yeni run kimliği üretir ve önceki run'a referans verir.
- Eski başarısız sonuç silinmez; yeni başarılı sonuç öncekinin audit izini kapatır.
- Mart yalnızca kendisine bağlı en son geçerli run PASS/WARN durumundaysa yayımlanabilir.
