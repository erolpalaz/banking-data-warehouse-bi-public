# Hafta 2 — Fiziksel Kurulum, Sentetik Veri ve Raw/Staging

| Gün | Hedef | Kapanış kanıtı | Durum |
|---|---|---|---|
| 1 | Ortam, raw/audit DDL, immutable snapshot yükleyici | Birim + canlı PostgreSQL entegrasyon testleri; tekrar yükleme/tarihçe kanıtı | 30/30 test geçti |
| 2 | Referans, müşteri ve hesap sentetik üretimi | Sabit seed ile aynı checksum; tarihçe ve FK kontrolü | İki üretim doğrulandı ve tüm dosyalar byte düzeyinde eşleşti |
| 3 | Kredi, taksit, ödeme ve işlem üretimi | Ödeme-allocation, anapara ve takvim kontrolü | 400 kredi ve 12.000 işlem doğrulandı. İki üretim birebir eşleşti. |
| 4 | Tipli staging ve karantina | Hata enjeksiyonlarının yakalanması; raw = accepted + quarantine | 19 tablo, sağlıklı örnekte 438/438 kabul; bozuk örnekte 4 = 1 kabul + 3 karantina |
| 5 | Uçtan uca raw/staging provası ve dokümantasyon | Tek komutta üretim, yükleme ve veritabanı kayıtlarıyla karşılaştırma | 1.815 görüntü, 368.369 kabul, 0 karantina. Tekrarda 0 yeni satır. [Koşu kaydı](../../PROJECT_STATUS.md#gün-5-tam-dönem-provası) |

Gün 1 kapanmadan Gün 2'ye geçilmez. Hafta 1'de tasarlanan tam boyutsal ambar,
martlar ve Power BI sonraki aşamalarda uygulanır; bugünkü foundation ile
tamamlanmış analitik platform aynı şey değildir.
