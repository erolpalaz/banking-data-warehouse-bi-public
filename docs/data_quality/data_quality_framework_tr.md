# Veri Kalitesi Çerçevesi

## 1. Amaç

Bu çerçeve, veri ambarına giren kayıtların yalnızca teknik olarak yüklenmesini değil, yönetim kararlarında kullanılabilecek düzeyde güvenilir olmasını sağlar. Kontroller kaynaktan Power BI martına kadar her katmanda kanıt üretir.

## 2. Kalite boyutları

| Boyut | Sorduğu soru | Bankacılık örneği |
|---|---|---|
| Completeness | Zorunlu değerler mevcut mu? | Başarılı müşteri işleminde müşteri ve hesap anahtarı var mı? |
| Uniqueness | Grain tekil mi? | Aynı hesap-gün-para birimi için iki bakiye var mı? |
| Validity | Değer tanımlı kurala uygun mu? | Gecikme günü negatif mi, kur pozitif mi? |
| Consistency | Alanlar birbirini destekliyor mu? | `is_npl=true` iken gecikme günü 90'dan küçük mü? |
| Referential integrity | Parent kayıt mevcut mu? | Hesap geçerli bir müşteriye bağlı mı? |
| Timeliness | Veri beklenen dönemde geldi mi? | Günlük bakiye T+1 takvimine uygun mu? |
| Reconciliation | Katmanlar arasında kayıt ve tutar korunmuş mu? | Kaynak mevduat toplamı warehouse toplamıyla eşleşiyor mu? |
| Accuracy proxy | Kontrollü iş kuralına uygun mu? | TRY dönüşümü doğru kur ve tarihle hesaplanmış mı? |

Gerçek müşteri verisinde dış dünya doğrulaması olmadığı için mutlak accuracy iddiasında bulunulmaz. Bunun yerine kontrollü sentetik gerçeklik ve iş kuralı uyumu ölçülür.

## 3. Önem seviyeleri

| Seviye | Ağırlık | Tanım | Varsayılan sonuç |
|---|---:|---|---|
| Critical | 5 | KPI'ı maddi biçimde yanlış gösterebilir, grain/anahtar bütünlüğünü bozar veya finansal mutabakatı geçersiz kılar | İlgili veri ürünü BLOCKED |
| High | 3 | Analizi belirgin etkiler fakat kontrollü tolerans veya owner kararıyla yönetilebilir | Eşik aşılırsa BLOCKED, aksi halde WARN |
| Medium | 1 | Kullanılabilirliği veya metadata kalitesini etkiler | WARN |

Kritik bir hata, toplam DQ skoru yüksek olsa dahi yayımlamayı engeller.

## 4. DQ skor yöntemi

Her kural için satır bazlı geçme oranı:

$$
pass\_rate_i = 1 - \frac{failed\_records_i}{evaluated\_records_i}
$$

Ağırlıklı veri kalite skoru:

$$
DQ\ Score = \frac{\sum_i weight_i \times pass\_rate_i}{\sum_i weight_i} \times 100
$$

Skor yalnızca özet göstergedir. Yayın kararı ayrıca aşağıdaki hard-gate koşullarını değerlendirir:

- Kritik kural başarısızlığı
- Finansal mutabakat başarısızlığı
- Schema contract başarısızlığı
- Kritik freshness başarısızlığı
- KPI fact'inde çözümlenmemiş kritik foreign key

## 5. Eşik profilleri

| Profil | Tanım |
|---|---|
| `zero_failures` | Başarısız kayıt sayısı sıfır olmalıdır |
| `max_failure_rate_0_1pct` | Başarısızlık oranı en fazla %0,1 olabilir |
| `exact_count` | Kayıt sayısı farkı sıfır olmalıdır |
| `money_original` | Aynı para biriminde mutlak fark en fazla 0,01 birim |
| `money_try` | Fark en fazla `max(0,01 TRY; |kaynak toplam| × 1e-8)` |
| `rate_precision` | Mutlak fark en fazla `1e-10` |
| `ratio_precision` | Pay/payda yeniden hesaplamasında fark en fazla `1e-8` |
| `warning_only` | Yayını bloklamaz, uyarı üretir |

Finansal dönüşümlerde erken yuvarlama yapılmaz. Hesaplama daha yüksek hassasiyetle tutulur; iki ondalık gösterim semantic/dashboard katmanında uygulanır.

## 6. Kontrol noktaları

```mermaid
flowchart TD
    A["Raw immutable data"] --> B["Schema and contract checks"]
    B --> C["Row and relationship checks"]
    C --> D["Accepted staging records"]
    C --> Q["Quarantine"]
    D --> W["Dimensions and facts"]
    W --> R["Reconciliation"]
    R --> G["Domain publish gate"]
    G --> M["Power BI marts"]
```

## 7. Audit veri yapıları

| Audit tablosu | Grain | Amaç |
|---|---|---|
| `audit.pipeline_run` | Bir pipeline çalışması | Başlangıç, bitiş, durum, beklenen veri tarihi |
| `audit.dq_rule_result` | Kural + veri seti + run | Değerlendirilen ve başarısız satır sayısı |
| `audit.quarantine_record` | Kaynak kayıt + run | Başarısız kayıt referansı ve hata nedenleri |
| `audit.reconciliation_result` | Mutabakat kontrolü + run + kırılım | Kaynak, hedef, fark ve tolerans |
| `audit.publish_decision` | Veri ürünü + run | PASS/WARN/BLOCKED kararı ve kanıtı |
| `audit.reprocess_event` | Karantina kaydı + tekrar işlem denemesi | Düzeltme ve yeniden yükleme izi |

## 8. Sorumluluk modeli

| Rol | Sorumluluk |
|---|---|
| Business owner | KPI tanımı ve maddi etki değerlendirmesi |
| Data owner | Kaynak veri kuralı ve düzeltme kararı |
| Data engineer | Kuralın çalışması, logging ve yeniden işleme |
| BI owner | Yalnızca onaylı martı yayımlamak |
| Data quality owner | Kural kataloğu, istisna ve kapanış kanıtı |

Portföy projesinde bu roller tek kişi tarafından simüle edilir; dokümanlarda sorumluluklar ayrı tutulur.

## 9. Kalite prensipleri

- Raw veri değiştirilmez veya sessizce silinmez.
- Hata kaydı, kural kimliği olmadan karantinaya alınmaz.
- Aynı run ve kayıt için yeniden işleme idempotent olmalıdır.
- Kalite skoru kritik hatayı maskeleyemez.
- DQ dashboardu diğer veri ürünleri BLOCKED olsa bile güncellenir.
- Waiver süreli, gerekçeli ve sahibine bağlıdır; kritik finansal mutabakat otomatik olarak waive edilemez.
- Sentetik veriye bilerek hata enjekte edilerek tespit performansı ölçülür.
