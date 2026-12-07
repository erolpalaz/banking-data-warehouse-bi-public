# User Story ve Acceptance Criteria

## US-001 — Yönetici performans özeti

**User story:** Üst yönetim kullanıcısı olarak mevduat, kredi, portföy kalitesi ve müşteri aktivitesini tek ekranda görmek istiyorum; böylece büyüme ile risk arasındaki dengeyi değerlendirebilirim.

**Acceptance criteria:**

- Seçilen rapor tarihi için toplam mevduat, brüt kredi, kredi/mevduat, PAR30, NPL ve aktif müşteri gösterilir.
- Her KPI onaylı katalogdaki formülle hesaplanır.
- Önceki ay sonuna göre değişim gösterilir.
- Kaynak yenilenme tarihi görünürdür.
- Kritik DQ hatası bulunan KPI için güvenilirlik uyarısı gösterilir veya yayımlama engellenir.

## US-002 — Portföy kalite analizi

**User story:** Risk yöneticisi olarak gecikmiş kredi bakiyelerini ürün, segment, şube ve gecikme bandına göre incelemek istiyorum; böylece bozulmanın kaynağını belirleyebilirim.

**Acceptance criteria:**

- Gecikme bantları `0`, `1–29`, `30–59`, `60–89`, `90+` şeklinde ayrılır.
- PAR30 ve NPL oranları bakiye ağırlıklı hesaplanır.
- Pay ve payda değerleri ayrıca görüntülenebilir.
- Write-off kayıtları aktif portföyden ayrıdır.
- Dashboard toplamı doğrulama SQL'iyle eşleşir.

## US-003 — Ürün ve segment büyümesi

**User story:** Bireysel bankacılık yöneticisi olarak mevduat ve kredi büyümesini ürün ve müşteri segmenti bazında karşılaştırmak istiyorum; böylece büyümeyi taşıyan veya gerileyen alanları belirleyebilirim.

**Acceptance criteria:**

- Cari ve önceki ay sonu bakiyeleri karşılaştırılır.
- Sıfır veya eksik önceki dönem bakiyesinde yanıltıcı yüzde üretilmez.
- TRY dışı bakiyeler onaylı kurla TRY eşdeğerine çevrilir.
- Toplam değişim ile alt kırılım katkıları mutabık olur.

## US-004 — Dijital kanal kullanımı

**User story:** Kanal yöneticisi olarak başarılı müşteri işlemlerinin ne kadarının mobil ve internet kanallarından geldiğini görmek istiyorum; böylece dijital kanal benimsenmesini izleyebilirim.

**Acceptance criteria:**

- Başarılı ve müşteri tarafından başlatılmış işlemler kullanılır.
- Mobil ve internet kanalları dijital olarak sınıflandırılır.
- İptal, reversal ve sistem içi teknik işlemler hariç tutulur.
- İşlem adedi ve TRY eşdeğer tutarı ayrı ölçüler olarak sunulur.

## US-005 — Veri kalite operasyonu

**User story:** Veri kalite sorumlusu olarak başarısız kalite kurallarını, etkilenen veri setini ve hata sayısını görmek istiyorum; böylece sorunları önceliklendirebilirim.

**Acceptance criteria:**

- Kural kimliği, önem seviyesi, veri seti, çalışma zamanı ve başarısız kayıt sayısı tutulur.
- Kritik kurallar ayrı gösterilir.
- Başarısız kayıtlar güvenli bir karantina çıktısına yönlendirilir.
- DQ skoru kritik hataların üzerini örtemez.
- Kural sonucu tekrar üretilebilir olmalıdır.

## US-006 — KPI soy ağacı

**User story:** BI analisti olarak bir KPI'ın kaynak alanlarını ve dönüşüm kurallarını görmek istiyorum; böylece hata analizi ve değişiklik etkisi değerlendirmesi yapabilirim.

**Acceptance criteria:**

- KPI → DAX/semantic measure → mart alanı → fact alanı → source alanı ilişkisi belgelenir.
- Formül değişikliği sürüm notuna eklenir.
- Veri sahibi ve teknik sahibi metadata içinde belirtilir.

## US-007 — Yeniden çalıştırılabilir veri hattı

**User story:** Veri mühendisi olarak veri üretim ve yükleme sürecini yapılandırma ile tekrar çalıştırmak istiyorum; böylece sonuçları farklı ortamda yeniden oluşturabilirim.

**Acceptance criteria:**

- Parolalar ve API anahtarları kod dışında tutulur.
- Aynı seed ve yapılandırma aynı sentetik temel kayıtları üretir.
- Tekrar yükleme kontrolsüz veri çoğalmasına neden olmaz.
- Başarısız adım log ve durum kodu üretir.
- Kurulum ve çalışma komutları README'de belgelenir.
