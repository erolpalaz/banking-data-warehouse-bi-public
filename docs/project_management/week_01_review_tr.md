# Hafta 1 Mimari Değerlendirme ve Kapanış

## Kabul edilen mimari

Kurgusal perakende banka için sentetik operasyonel kaynaklar → raw → staging → tarihsel dimension/atomic fact → tematik mart → Power BI zinciri tasarlandı. Audit/kalite sonuçları ve domain bazlı yayın kapısı çapraz kontrol katmanıdır. Kaynak tablo/alanları `source_contracts.yml`, dönüşüm bağı ve KPI izi `source_to_target.yml`, test senaryoları `synthetic_scenarios.yml` ile izlenir. Şu an yalnızca sözleşme doğrulama kodu çalışır; veri hattı henüz uygulanmamıştır.

## Çıkış kriteri değerlendirmesi

| Hafta 1 kriteri | Tasarım kanıtı | Durum |
|---|---|---|
| İş gereksinimleri ve KPI'lar | Charter, BRD, KPI-001..010 | Tasarım tamam |
| Kaynak tablolar ve veri sözleşmeleri | 19 tablo; grain, tip, yenilenme, 5 ingestion metadata alanı | Tasarım tamam |
| Fact/dimension grain ve anahtarlar | 7 fact, 11 dimension, SCD2/surrogate key kararları | Tasarım tamam |
| Kritik DQ kuralları | 66 kural, kritik hard-gate, 7 mutabakat kodu | Tasarım tamam; henüz uygulanmadı |
| Her KPI kaynak alanına izlenebilir | KPI-001..009 için eşleme ID'leri; KPI-010 için kural sonucu/audit kaynağı | Tasarım tamam |
| Makineyle karşılıklı tutarlılık | YAML referansları ve kontrollü hata testleri | Doğrulandı; finansal hesaplama henüz test edilmedi |

## Karar kaydı

| ID | Karar | Gerekçe / etki |
|---|---|---|
| ADR-01 | MVP kur türü `MID`, TRY kuru 1, fallback en fazla 5 takvim günü | Kuru saklayan ve tarihe bağlayan tek dönüşüm politikası; seri seçimi resmî kaynaktan doğrulanacak |
| ADR-02 | Olağan faiz tahakkuku kredi anaparası roll-forward'ına dahil edilmez | Anapara/faiz ayrı ölçülerdir; yanlış brüt kredi tutarını önler |
| ADR-03 | KPI-008 mevduat/kredi için ayrı `balance_type` serisidir | Farklı stokların tek büyüme oranına karışmasını önler |
| ADR-04 | Fact tüm reversal olaylarını korur; mart cutoff'a kadar terslenmiş orijinali dışlar | Audit izi, tarihsel sonuç ve sonradan gelen düzeltme ayrılır |
| ADR-05 | Kredi DPD oldest unpaid due date >0,01 ve 30/90 gün | Basit açıklanabilir proje tanımı; düzenleyici NPL sınıflandırması değildir |
| ADR-06 | Kaynak anlık tabloları ve historical segment/branch, ay sonu cutoff'a göre eşlenir | Gelecek bilgi sızıntısını ve geçmişe güncel segment uygulamasını önler |

## Riskler ve somut takip işi

1. **Kaynak tarihçesi:** `src_customer`/`src_account`/`src_loan` güncel tablo hali geçmiş ay sonlarını tek başına yeniden üretmez. Sözleşmede günlük immutable raw snapshot ve `source_extract_date` zorunlu seçildi; Hafta 2'de bu capture mekanizması, eksik gün/replay davranışı ve as-of fixture'ı uygulanacak. Geçmiş KPI buna kadar yalnızca simülasyon sözleşmesidir.
2. **Resmî kur/seri seçimi:** Kullanılacak gerçek seri, lisans/API/iş günü ve yayın gecikmesi doğrulanmadı. Hafta 2'de veri kaynağı ve `source_label` kanıtı eklenecek. Sağlıklı fixture'daki sentetik kur resmî diye sunulmayacak.
3. **Tarih ve geç gelen olay:** Cutoff sonrası ödeme/reversal geçmiş raporu değiştirir. Hafta 2'de immutable raw, run ID, restatement ve golden set ile tekrar çalıştırma test edilecek.
4. **Çift sayım ve statü:** İç transferler ve kredi tahsilatının işlem fact'inde ikinci görünümü işlem hacmi iş tanımını etkileyebilir. MVP'de olay adedi ve gross tutar açıkça etiketlenir; para akışı net hacmi iddiası yapılmaz. İleride business rule ve karşı taraf referansı gerekecek.
5. **Örneklem temsiliyeti:** Sentetik veriden gerçek banka performansı veya model başarısı çıkarılmaz.

## Hafta 2'ye geçiş tanımı

Hafta 1 **tasarım kapısı** bu rapor ve doğrulama testleriyle tamamlanır. Hafta 2 / Gün 1'de çalışma ortamı, fiziksel DDL ve as-of kaynak tarihçesi kararı ele alınacak; kodun çalışması, gerçek finansal mutabakat ve Power BI kapıları ayrı ayrı doğrulanmadan “tamamlandı” sayılmayacak.
