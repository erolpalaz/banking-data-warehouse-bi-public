# Proje Anlatımı — Türkçe v0.1

Bir bankada yönetici raporları farklı operasyonel kaynaklardan manuel derlendiğinde aynı “toplam mevduat” veya “NPL” metriği farklı tanımlarla üretilebilir. Bu projenin amacı, kurgusal bir Türk perakende bankasında müşteri, hesap, kredi ve işlem verilerini açık bir iş kararı ve veri kalitesi çerçevesiyle yönetici raporuna dönüştürmektir.

İlk hafta iş gereksinimleri ve on KPI tanımladım. Kaynak sistemlerdeki iş anahtarlarından yedi fact ve on bir conformed dimension'a uzanan modeli kurdum. Bakiyeleri zaman içinde toplamama, kredi gecikmesini bakiye ağırlıklı hesaplama, tarihsel müşteri segmenti/şube için SCD Type 2 kullanma ve reversal olaylarını silmeden uygun işlem KPI'larından ayırma kararlarını belgeledim. 66 kalite kuralı ve alan bazlı yayın kapısı tasarladım; ardından kaynak alanlarını KPI'lara kadar izlenebilir hale getirdim.

Bu aşamada **çalışır veri hattı, ölçülmüş iş etkisi veya canlı Power BI ekranı yoktur**. Sonraki aşamada sentetik operasyonel veri, resmî kaynaklardan uygun referans serileri, PostgreSQL/dbt dönüşümleri, SQL mutabakatı ve raporlama katmanı uygulanacak. Değeri, farklı birimlerin aynı filtre ve zaman kesitinde güvenilir mevduat, kredi kalitesi ve kanal kullanım metriklerine erişebilmesidir; bu değer henüz ölçülmüş bir sonuç değildir.
