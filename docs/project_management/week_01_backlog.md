# Hafta 1 Backlog'u

## Haftanın amacı

Kodlamaya başlamadan önce iş problemi, KPI tanımları, kaynak sistemler, veri modeli ve kalite beklentilerini onaylamak.

## Gün 1 — İş problemi ve kapsam

Durum: **Tamamlandı ve onaylandı**

- Gerçek iş problemi
- Hedef kullanıcılar
- İş değeri
- Kapsam içi/kapsam dışı
- İlk 10 yönetim KPI'ı

## Gün 2 — Kaynak sistem analizi ve kavramsal model

Durum: **Tamamlandı**

- Sentetik operasyonel kaynak sistemleri
- Kaynak tablo granülerliği ve iş anahtarları
- Kavramsal varlıklar ve ilişkiler
- Kaynak veri riskleri
- Açık modelleme kararları

Kapanış çıktıları:

- `source_system_inventory_tr.md`
- `conceptual_data_model.md`
- `week_01_day_02_completion.md`
- Onaylanmış kaynak kapsamı

## Gün 3 — Boyutsal model ve granülerlik

Durum: **Tamamlandı**

- Fact/dimension sınıflandırması
- Her fact tablosunun grain tanımı
- Surrogate key ve business key yaklaşımı
- Slowly Changing Dimension kararları
- İlk yıldız şema

Kapanış çıktıları:

- `dimensional_model_tr.md`
- `key_and_scd_strategy_tr.md`
- `data_warehouse_bus_matrix.md`
- `star_schemas.md`
- `dimensional_data_dictionary_tr.md`
- `kpi_lineage_matrix_tr.md`
- `week_01_day_03_completion.md`

## Gün 4 — Veri kalitesi ve mutabakat tasarımı

Durum: **Tamamlandı**

- Kritik/yüksek/orta kalite kuralları
- Uniqueness, completeness, validity ve referential integrity
- Kaynak-hedef bakiye mutabakatları
- Hata karantinası ve yayımlama kapısı

Kapanış çıktıları:

- `data_quality_framework_tr.md`
- `data_quality_rule_catalog_tr.md`
- `reconciliation_framework_tr.md`
- `quarantine_publish_gate_tr.md`
- `day_04_data_quality_test_scenarios_tr.md`
- `data_quality_rules.yml`
- `week_01_day_04_completion.md`

## Gün 5 — Kaynak-hedef eşleme ve haftalık kapanış

Durum: **Tasarım ve sözleşme düzeyinde tamamlandı**

- KPI → mart → fact → source izlenebilirliği
- Sentetik veri üretim senaryoları
- Haftalık mimari değerlendirme
- Türkçe ve İngilizce proje anlatımı v0.1

Kapanış çıktıları:

- `source_contracts.yml`, `source_to_target.yml`, `synthetic_scenarios.yml`
- `source_to_target_mapping_tr.md`, `synthetic_data_scenarios_tr.md`
- `week_01_review_tr.md`, `week_01_day_05_completion.md`
- `project_narrative_tr.md`, `project_pitch_en.md`
- `validate_week01_contracts.py` ve üç otomatik test

## Hafta 1 çıkış kriteri

- İş gereksinimleri ve KPI'lar onaylıdır.
- Kaynak tablolar ve veri sözleşmeleri tanımlıdır.
- Boyutsal modelin grain ve anahtarları nettir.
- Kritik veri kalite kuralları belirlenmiştir.
- Her KPI en az bir kaynak alanına kadar izlenebilir.

**Kapanış:** Bu beş kriter mantıksal tasarım/sözleşme düzeyinde karşılandı. Çalışan ETL, hesaplanmış golden KPI, resmî referans veri alımı ve Power BI doğrulaması daha sonra yapılacaktır.
