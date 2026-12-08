# Yerel Kurulum ve Test — Windows / Linux / macOS

## Gereksinim ve kapsam

Paketin `pyproject.toml` dosyasında asgari Python sürümü 3.11’dir. Uçtan uca doğrulama için hem
proje hem dbt ortamını Python 3.12 ile oluştur. Sabitlenmiş dbt bağımlılıkları
Python 3.14 üzerinde başlatma sırasında hata verir. PostgreSQL entegrasyon
testleri ayrıca Docker Engine ve Compose v2 (Windows'ta Docker Desktop)
kullanır. Tarihli doğrulama sonuçları `PROJECT_STATUS.md` dosyasındadır.

## Windows PowerShell

Proje klasöründe:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

`.env` içindeki **POSTGRES_PASSWORD** ve **POSTGRES_TEST_PASSWORD** alanlarını
iki ayrı, yalnızca yerel geliştirme için seçtiğin parola ile doldur.
Parolaları sohbete, Git'e veya ekran görüntüsüne ekleme. Mevcut `.env` varsa
üzerine kopyalama; yalnızca eksik alanları ekle.

```powershell
docker compose up -d --wait postgres
.\.venv\Scripts\python.exe -m banking_dw.cli check-db
.\.venv\Scripts\python.exe -m banking_dw.cli migrate
.\.venv\Scripts\python.exe scripts\run_tests.py
```

Entegrasyon testleri dbt görünümlerini de kurup sınar. Önce ayrı dbt ortamını
oluştur, ardından test servisini başlat:

```powershell
py -3.12 -m venv dbt/.venv
.\dbt\.venv\Scripts\python.exe -m pip install -r dbt/requirements.txt
docker compose --profile test up -d --wait postgres-test
.\.venv\Scripts\python.exe scripts\run_tests.py --integration
```

Varsayılan çalıştırıcı `BANKING_ALLOW_DB_TESTS` ve `BANKING_TEST_DSN` değerlerini test sürecinden kaldırır. Böylece açık bir veritabanı oturumu bulunan bir terminalde bile çevrimdışı testler veritabanına yazmaz. `unittest` bu durumda PostgreSQL sınıflarını keşfeder ve `skipped` olarak raporlar.

- Gün 3'teki 13 entegrasyon testi raw yüklemede tekrar, eşzamanlılık, tarihçe, revizyon, hata kaydı, veri bütünlüğü ve migration davranışını kapsar.
- Gün 4'te eklenen 5 entegrasyon testi gerçek PostgreSQL kolon tiplerini, karantina ve düzeltme revizyonunu, boş/geçersiz snapshot'ı, mutabakatsız işlemin geri alınmasını ve eşzamanlı staging'i kapsar.
- Gün 5'in entegrasyon testi raw kaydından hemen sonra staging'i keser. Aynı girdiyle yeni bir klasörde yüklemeyi tamamlar ve üçüncü koşuda yeni satır yazılmadığını doğrular.
- `--integration` ile çalıştırıcı, bağlantının PostgreSQL küme kimliğini Compose içindeki `postgres-test` hizmetinden aldığı kimlikle karşılaştırır. Veritabanı `banking_dw_test`, rol `banking_test` olmalıdır. Hizmet, kimlik veya bağlantı doğrulanamazsa test keşfi başlamadan komut hata kodu verir. Bu kipte bir testin atlanması da hata sayılır.

## Linux / macOS

Aşağıdaki komutlar Linux ve macOS için uyarlanmıştır. Temiz kurulum doğrulaması
Windows üzerinde yapıldı.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp -n .env.example .env
# Fill both local passwords in .env without committing it.
docker compose up -d --wait postgres
.venv/bin/python -m banking_dw.cli check-db
.venv/bin/python -m banking_dw.cli migrate
.venv/bin/python scripts/run_tests.py
python3.12 -m venv dbt/.venv
dbt/.venv/bin/python -m pip install -r dbt/requirements.txt
docker compose --profile test up -d --wait postgres-test
.venv/bin/python scripts/run_tests.py --integration
```

## İki günlük küçük örnek

Windows'ta aşağıdaki `python` yerine `.\.venv\Scripts\python.exe`,
Linux'ta `.venv/bin/python` kullan:

```bash
python -m banking_dw.cli ingest --source SYNTHETIC_CRM --dataset src_customer --extract-date 2025-01-01 --file data/sample/customer_day1.jsonl
python -m banking_dw.cli ingest --source SYNTHETIC_CRM --dataset src_customer --extract-date 2025-01-02 --file data/sample/customer_day2.jsonl
python -m banking_dw.cli ingest --source SYNTHETIC_CRM --dataset src_customer --extract-date 2025-01-01 --file data/sample/customer_day1.jsonl
```

Beklenen sıra: SUCCEEDED (2 satır), SUCCEEDED (2 satır), REPLAYED (0 yeni satır).
Bu değerler küçük örneğin beklenen çıktısını tarif eder.

`sql/examples/source_history.sql` sorgularıyle iki günün şehir kodu farkını,
raw sayımlarını ve audit durumunu inceleyebilirsin.

## Çalıştırma güvenliği

- Entegrasyon testleri `banking_dw_test` adındaki ayrı DB ve ayrı container/volume
  kullanır. `--integration` açık seçilmeden DB testleri çalışmaz.
- Testler eski test verisini silmez; her çalıştırmada benzersiz kaynak kodu üretir.
- Normal durdurma: `docker compose --profile test stop`. Volume silme komutunu
  rutin temizlik gibi kullanma; geliştirme/test verisini kaybedebilirsin.
- `postgres:16` major sürüm etiketi kullanıldı; image digest pinning henüz yok.
  Production kurulumu veya tam bağımlılık lock dosyası iddiası yapılmıyor.
- Gün 4'te `stg` şemasına tipli kaynak tabloları eklendi. Ambar ve mart yüklemeleri sonraki aşamalara aittir.
