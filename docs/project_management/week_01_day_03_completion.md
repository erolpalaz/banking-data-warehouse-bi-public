# Hafta 1 / Gün 3 Tamamlama Raporu

## Günün hedefi

Day 2'de onaylanan operasyonel kaynak modelini, yönetim raporlamasına uygun fact ve dimension tablolarından oluşan mantıksal veri ambarı modeline dönüştürmek.

## Yapılan çalışmalar

### 1. Analitik katmanlar ayrıldı

`raw`, `stg`, `dw`, `mart` ve `audit` katmanlarının sorumlulukları belirlendi. Kaynak verinin izini kaybetmeden temizlenmesi ve raporlanması için her katmanın iş kuralı sınırı tanımlandı.

### 2. On bir conformed dimension tasarlandı

Date, Customer, Account, Loan, Product, Branch, Channel, Currency, Transaction Type, DQ Rule ve Indicator dimension'ları oluşturuldu. Ortak dimension kullanımı bus matrix ile kontrol edildi.

### 3. Yedi fact süreci tasarlandı

| Fact | Grain | Fact türü |
|---|---|---|
| Günlük hesap bakiyesi | Hesap + gün + para birimi | Periodic snapshot |
| Finansal işlem | Bir işlem olayı | Transaction fact |
| Aylık kredi snapshot | Kredi + ay sonu | Periodic snapshot |
| Kredi ödeme dağıtımı | Ödeme + dağıtım satırı | Transaction fact |
| Günlük döviz kuru | Tarih + para birimi + kur tipi | Reference fact |
| Dış gösterge gözlemi | Gösterge + dönem + revizyon | Observation fact |
| Veri kalite sonucu | Kural + veri seti + pipeline run | Audit fact |

### 4. Ölçü davranışları belirlendi

- İşlem ve ödeme tutarları additive kabul edildi.
- Hesap ve kredi bakiyeleri semi-additive olarak sınıflandırıldı.
- Gecikme günü, oran, kur ve DQ başarı oranı non-additive olarak işaretlendi.
- Oranların pay ve paydadan yeniden hesaplanması zorunlu tutuldu.

### 5. Anahtar stratejisi oluşturuldu

- Kaynak business key'ler lineage için korunacak.
- Dimension ilişkileri surrogate key ile kurulacak.
- `0` Unknown/Late Arriving, `-1` Not Applicable üyesi olarak ayrıldı.
- Geçersiz kayıtlar Unknown'a sessizce bağlanmayacak; kalite/karantina sürecine gidecek.
- Fact'ler SCD Type 2 key'lerini olay tarihine göre çözecek.

### 6. SCD kararları verildi

- Customer, Account, Loan, Product, Branch ve Indicator için Type 2 tarihçe kullanılacak.
- Date ve Currency Type 0 olacak.
- Channel ve Transaction Type Type 2 olacak; dijital sınıf ve KPI uygunluk tarihçesi korunacak.
- DQ rule değişikliği yeni `rule_version` üretecek.

### 7. Yıldız şemalar oluşturuldu

- Mevduat ve bakiye yıldızı
- İşlem ve kanal yıldızı
- Kredi portföy yıldızı
- Kredi tahsilat yıldızı
- Dış gösterge, kur ve veri kalite yıldızları

Power BI'da dimension → fact tek yönlü, bire-çok ilişki standardı seçildi. Fact-to-fact doğrudan ilişki ve otomatik tarih tablosu yasaklandı.

### 8. KPI lineage tamamlandı

On yönetim KPI'ı hedef mart, analitik fact, conformed dimension ve operasyonel kaynağa kadar eşlendi.

### 9. Makine tarafından okunabilir model sözleşmesi oluşturuldu

Dimension, fact, grain, SCD ve ölçü toplamsallığı kararları `metadata/dimensional_model.yml` dosyasına aktarıldı. Bu sözleşme sonraki aşamalarda dbt modeli ve dokümantasyon arasındaki sapmaları otomatik kontrol etmek için kullanılacaktır.

## Neden yıldız şema seçildi?

- Yönetim KPI'larının ortak dimension'larla tutarlı filtrelenmesini sağlar.
- Power BI modelini sadeleştirir.
- Operasyonel normalize tabloların karmaşık join yükünü rapordan ayırır.
- Grain ve toplamsallık hatalarını görünür kılar.
- Kredi, fraud ve NPL projelerinin aynı bankacılık dimension'larını tekrar kullanmasını sağlar.

## Bilerek henüz yapılmayanlar

- PostgreSQL fiziksel DDL ve index/partition kararları
- dbt model SQL'leri
- Veri kalite kural kodları
- Kaynak-hedef kolon eşleme dosyası
- Sentetik veri üretimi

Day 4 veri kalitesi ve mutabakat tasarımına; Day 5 source-to-target mapping'e odaklanacaktır. Kodlama, iş ve veri sözleşmesi onayından sonra başlayacaktır.

## Day 3 kabul kriterleri

| Kriter | Durum | Kanıt |
|---|---|---|
| Her fact'in tek ve açık grain'i bulunuyor | Geçti | Boyutsal model ve veri sözlüğü |
| Ölçülerin toplamsallığı tanımlı | Geçti | Boyutsal model |
| Business/surrogate key ayrımı açık | Geçti | Anahtar ve SCD stratejisi |
| Tarihsel attribute davranışı tanımlı | Geçti | SCD matrisi |
| Fact'ler ortak dimension kullanıyor | Geçti | Bus matrix |
| Power BI ilişki standardı belirli | Geçti | Yıldız şemalar |
| On KPI fact ve kaynağa izlenebilir | Geçti | KPI lineage matrisi |
| Model kararları makine tarafından okunabilir | Geçti | YAML model sözleşmesi |
| Açık Day 3 modelleme kararı kalmadı | Geçti | Bu rapor |

## Sonuç

**Hafta 1 / Gün 3 tamamlanmıştır.** Sıradaki aşama Hafta 1 / Gün 4 veri kalite, mutabakat, karantina ve yayımlama kapısı tasarımıdır.
