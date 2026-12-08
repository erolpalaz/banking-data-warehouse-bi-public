# Proje Anlatımı — Türkçe

Bir bankada yönetici raporları farklı operasyonel kaynaklardan manuel derlendiğinde aynı “toplam mevduat” veya “NPL” metriği farklı tanımlarla üretilebilir. Bu projenin amacı, kurgusal bir Türk perakende bankasında müşteri, hesap, kredi ve işlem verilerini açık bir iş kararı ve veri kalitesi çerçevesiyle yönetici raporuna dönüştürmektir.

İlk hafta iş gereksinimleri ve on KPI tanımladım. Kaynak sistemlerdeki iş anahtarlarından yedi fact ve on bir conformed dimension'a uzanan modeli kurdum. Bakiyeleri zaman içinde toplamama, kredi gecikmesini bakiye ağırlıklı hesaplama, tarihsel müşteri segmenti/şube için SCD Type 2 kullanma ve reversal olaylarını silmeden uygun işlem KPI'larından ayırma kararlarını belgeledim. 66 kalite kuralı ve alan bazlı yayın kapısı tasarladım; ardından kaynak alanlarını KPI'lara kadar izlenebilir hale getirdim.

## Sentetik vaka · Ay sonu yayını bloke olduğunda kredi/mevduat oranı

Kurgusal bankanın yöneticisi, yeni ay sonu yayını bloke olduğunda güncellik uyarısını ve hâlâ kullanılabilen son güvenilir oranı aynı raporda görmek istiyor.

1. **Kaynaktan ambara.** Sentetik kredi kayıtları ve günlük hesap bakiyeleri raw katmanına snapshot revizyonları olarak alınır. Staging doğrulamasından geçen kayıtlar `fact_loan_snapshot_monthly` ve `fact_account_balance_daily` tablolarını besler. [Senaryo betiği](../../scripts/prepare_executive_kpi003.py)
2. **Yayın kararı.** Yönetici KPI yayın kapısı, kapanışın bakiye, kredi ve kur girdilerini değerlendirir. SQL görünümü banka ve kur kaynağı çifti başına hem son kararı hem de son `PASS` veya `WARN` kararının sabitlediği snapshot kimliklerini sunar. REC-007 betiği bu karar kayıtlarını doğrudan ekleyerek SQL ve Power BI’ın kararları nasıl kullandığını sınar. [Yayın kapısı](../../src/banking_dw/publication.py) · [Yayın kararı görünümü](../../sql/migrations/035_executive_publication_pointer.sql)
3. **Power BI sonucu.** `audit.executive_trusted_kpis` görünümü, bakiyeleri kararın sabitlediği snapshot’lardan hesaplar. Power BI bu görünümü içe aktarır ve oranı DAX `DIVIDE` ile hesaplar. `SYN-KPI003-FX-PRIOR` için 31 Aralık 2025 kararı `BLOCKED` ve güncellik uyarısı açık. Rapor, 30 Kasım 2025 kapanışından gelen 275,25 TRY brüt kredi bakiyesini 200,00 TRY mevduata böler ve **%137,63** gösterir. `SYN-KPI003-FX-FIRST` çiftinin güvenilir kapanışı bulunmadığından oran boştur. [Güvenilir SQL görünümü](../../sql/migrations/043_executive_trusted_balance_growth.sql) · [DAX karşılaştırması](../../powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-003.dax)

README’deki Power BI doğrulama adımlarında KPI-003 yönergesini izleyerek altı sentetik vakayı yeniden üretebilirsiniz. Raporu `SYN-REC007-KPI003-RATIO` banka kaynağına filtreleyin. [Power BI kurulum ve doğrulama adımları](../../README.md#open-the-synthetic-executive-publication-report)
