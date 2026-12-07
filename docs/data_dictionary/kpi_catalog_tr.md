# Yönetim KPI Kataloğu

## Genel ilkeler

- Raporlama para birimi TRY'dir.
- Stok göstergeleri seçilen gün veya ay sonu itibarıyla hesaplanır.
- Akış göstergeleri açıkça belirtilen tarih aralığını kullanır.
- Pay ve payda aynı filtre bağlamında hesaplanır.
- Eksik payda durumunda sıfıra bölme gizlenmez; sonuç `NULL/Not Available` olur.
- Sentetik banka metriği ile resmî sektör metriği aynı seriymiş gibi birleştirilmez.

## KPI-001 — Toplam mevduat / Total Deposits

| Alan | Tanım |
|---|---|
| İş amacı | Fonlama tabanının büyüklüğünü izlemek |
| Formül | Seçilen tarihte aktif mevduat hesaplarının TRY eşdeğeri gün sonu bakiye toplamı |
| Grain | Rapor tarihi. Aylık yönetici martında takvim ayı sonu. |
| Önerilen kaynak | `src_account`, `src_daily_account_balance`, `src_product`, `src_fx_rate` |
| Önerilen fact | `fact_account_balance_daily` |
| Hariç tutma | Kapalı tarihinden sonraki hesaplar, teknik hesaplar, geçersiz bakiye kayıtları |
| Yenilenme | Günlük, simüle T+1 |
| Kontrol | Kaynak para birimi toplamları ve TRY dönüşüm mutabakatı |

## KPI-002 — Brüt kredi bakiyesi / Gross Loan Balance

| Alan | Tanım |
|---|---|
| İş amacı | Aktif kredi risk büyüklüğünü izlemek |
| Formül | Seçilen ay sonu snapshot'ında aktif ve kayıttan düşülmemiş kredilerin ödenmemiş anaparalarının TRY eşdeğeri toplamı |
| Grain | Snapshot tarihi |
| Önerilen kaynak | `src_loan`, `src_loan_payment`, `src_loan_payment_allocation`, `src_loan_status_event`, `src_fx_rate` |
| Önerilen fact | `fact_loan_snapshot_monthly` |
| Hariç tutma | İptal edilmiş başvurular, kullandırılmamış krediler; write-off ayrı sınıflanır |
| Yenilenme | Aylık snapshot; gerekli ara hesaplamalar günlük olabilir |
| Kontrol | Başlangıç anapara + kullandırım + anaparaya açıkça kapitalizasyon - anapara tahsilatı - anapara write-off mutabakatı; MVP kapitalizasyonu sıfırdır. Olağan faiz tahakkuku anaparaya eklenmez. |

## KPI-003 — Kredi/mevduat oranı / Loan-to-Deposit Ratio

| Alan | Tanım |
|---|---|
| İş amacı | Kredi büyüklüğünün mevduat tabanına oranını izlemek |
| Formül | Brüt kredi bakiyesi / toplam mevduat |
| Grain | Rapor tarihi veya ay sonu |
| Önerilen kaynak | KPI-001 ve KPI-002 |
| Önerilen mart | `mart_executive_kpi` |
| Kural | Payda sıfır veya eksikse sonuç üretilmez |
| Kontrol | Alt KPI sonuçlarıyla tekrar hesaplama |

## KPI-004 — PAR30 / Portfolio at Risk 30+

| Alan | Tanım |
|---|---|
| İş amacı | Erken portföy bozulmasını bakiye ağırlıklı izlemek |
| Formül | `days_past_due >= 30` olan aktif kredi bakiyesi / brüt kredi bakiyesi |
| Grain | Snapshot tarihi |
| Önerilen kaynak | Kredi ve taksit/ödeme verileri |
| Önerilen fact | `fact_loan_snapshot_monthly` |
| Hariç tutma | Write-off edilmiş krediler aktif portföyden ayrılır |
| Kontrol | Gecikme bandı bakiyelerinin toplam brüt krediye eşitliği |

## KPI-005 — NPL oranı / Non-Performing Loan Ratio

| Alan | Tanım |
|---|---|
| İş amacı | Sorunlu kredi yoğunluğunu izlemek |
| Formül | `days_past_due >= 90` olan aktif kredi bakiyesi / brüt kredi bakiyesi |
| Grain | Snapshot tarihi |
| Önerilen source/fact | PAR30 ile aynı, farklı gecikme eşiği |
| Not | Bu eşik proje içi operasyonel tanımdır; mevzuat yorumu olarak sunulmaz |
| Kontrol | NPL bakiyesinin PAR30 bakiyesini aşmaması |

## KPI-006 — Aktif müşteri / Active Customers

| Alan | Tanım |
|---|---|
| İş amacı | Bankayı düzenli kullanan müşteri tabanını izlemek |
| Formül | Seçilen tarih dahil son 30 günde en az bir başarılı, müşteri tarafından başlatılmış finansal işlemi olan tekil müşteri sayısı |
| Grain | Rapor tarihi |
| Önerilen kaynak | `src_customer`, `src_account`, `src_transaction` |
| Önerilen mart | `mart_customer_activity` |
| Hariç tutma | Sistem işlemleri, ücret tahakkukları, başarısız/iptal/reversal kayıtları |
| Kontrol | Müşteri tekilleştirme ve 30 günlük pencere sınır testi |

## KPI-007 — Dijital işlem payı / Digital Transaction Share

| Alan | Tanım |
|---|---|
| İş amacı | Mobil ve internet kanalı benimsenmesini izlemek |
| Formül | Dijital kanaldaki uygun işlem adedi / tüm kanallardaki uygun işlem adedi |
| Grain | Seçilen tarih aralığı |
| Önerilen kaynak | `src_transaction`, `src_channel` |
| Önerilen fact | `fact_transaction` |
| Dijital sınıf | Mobil ve internet |
| Kontrol | Kanal sınıflarının toplam uygun işlem adedine eşitliği |

## KPI-008 — Aylık bakiye büyümesi / Monthly Balance Growth

| Alan | Tanım |
|---|---|
| İş amacı | Mevduat veya kredi stokundaki aylık değişimi izlemek |
| Formül | `(Cari ay sonu bakiye - önceki ay sonu bakiye) / önceki ay sonu bakiye` |
| Seri ayrımı | Mevduat ve kredi için ayrı `balance_type` değeri; iki stok tek seride birleştirilmez |
| Grain | Ay sonu ve seçilen kırılım |
| Kural | Önceki dönem sıfır/eksikse yüzde yerine `Not Available` |
| Önerilen fact | Bakiye türüne göre ilgili snapshot/günlük bakiye fact'i |
| Kontrol | Mutlak değişim ile alt kırılım katkılarının mutabakatı |

## KPI-009 — İşlem adedi ve tutarı / Transaction Count and Amount

| Alan | Tanım |
|---|---|
| İş amacı | Müşteri finansal aktivitesini izlemek |
| Formül | Uygun başarılı işlemlerin adedi ve TRY eşdeğeri tutar toplamı |
| Grain | Tarih aralığı ve seçilen boyutlar |
| Önerilen source/fact | `src_transaction` → `fact_transaction` |
| Hariç tutma | Başarısız, iptal, reversal ve teknik sistem hareketleri |
| Kontrol | Durum ve kanal kırılımlarının genel toplamla mutabakatı |

## KPI-010 — Veri kalite skoru / Data Quality Score

| Alan | Tanım |
|---|---|
| İş amacı | Veri ürününün kalite durumunu özetlemek |
| Formül | `100 × Σ(ağırlık × kural geçme oranı) / Σ(ağırlık)`. Kural geçme oranı `(değerlendirilen − başarısız) / değerlendirilen` değeridir. Yalnızca değerlendirilen kurallar dahil edilir. |
| Ağırlık | Critical: 5, High: 3, Medium: 1 |
| Grain | Pipeline run kimliği ve veri seti |
| Önerilen mart | `mart_data_quality_run` |
| Kritik kural | En az bir kritik hata varsa yayın kapısı başarısızdır; toplam skor bunu geçersiz kılamaz |
| Kontrol | Kural seviyesindeki sonuçlardan tekrar hesaplama |

## Değişiklik yönetimi

Her KPI değişikliği aşağıdakileri içermelidir:

1. İş gerekçesi
2. Eski ve yeni formül
3. Etkilenen rapor ve veri martları
4. Geriye dönük hesaplama kararı
5. İş ve teknik sahip onayı
6. Sürüm tarihi
