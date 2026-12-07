-- Independent synthetic training fixture. No official holiday inputs.
-- 005 is retired from fresh installs. Preserve its original checksum in
-- existing ledgers; upgrade only the known baseline.
DO $$
DECLARE
    legacy_hash text;
BEGIN
    SELECT sha256 INTO legacy_hash FROM audit.schema_migration WHERE name='005_date_dimension.sql';
    IF legacy_hash IS DISTINCT FROM 'f1e6f84708bfccd05225a991c7846d37c543cf6f16c2d9d5cce7cf165293333f'
       AND (legacy_hash IS NOT NULL OR to_regclass('dw.dim_date') IS NOT NULL) THEN
        RAISE EXCEPTION 'Unrecognised date dimension baseline';
    END IF;
    IF legacy_hash IS NOT NULL AND to_regclass('dw.dim_date') IS NULL THEN
        RAISE EXCEPTION 'Audited date dimension is missing';
    END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS dw.dim_date (
    date_key integer PRIMARY KEY,
    full_date date UNIQUE,
    member_code text GENERATED ALWAYS AS
        (CASE date_key WHEN 0 THEN 'UNKNOWN' WHEN -1 THEN 'NOT_APPLICABLE' END) STORED,
    session_type text CHECK (session_type IN ('FULL', 'HALF', 'CLOSED')),
    previous_business_date_key integer REFERENCES dw.dim_date,
    is_business_day boolean GENERATED ALWAYS AS (session_type IN ('FULL','HALF')) STORED,
    day_of_month integer GENERATED ALWAYS AS (extract(day FROM full_date)::int) STORED,
    day_of_week integer GENERATED ALWAYS AS (extract(isodow FROM full_date)::int) STORED,
    day_name_tr text GENERATED ALWAYS AS
        ((ARRAY['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar'])[extract(isodow FROM full_date)::int]) STORED,
    day_name_en text GENERATED ALWAYS AS
        ((ARRAY['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'])[extract(isodow FROM full_date)::int]) STORED,
    week_of_year integer GENERATED ALWAYS AS (extract(week FROM full_date)::int) STORED,
    iso_week_year integer GENERATED ALWAYS AS (extract(isoyear FROM full_date)::int) STORED,
    month_number integer GENERATED ALWAYS AS (extract(month FROM full_date)::int) STORED,
    month_name_tr text GENERATED ALWAYS AS
        ((ARRAY['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık'])[extract(month FROM full_date)::int]) STORED,
    month_name_en text GENERATED ALWAYS AS
        ((ARRAY['January','February','March','April','May','June','July','August','September','October','November','December'])[extract(month FROM full_date)::int]) STORED,
    quarter_number integer GENERATED ALWAYS AS (extract(quarter FROM full_date)::int) STORED,
    calendar_year integer GENERATED ALWAYS AS (extract(year FROM full_date)::int) STORED,
    is_weekend boolean GENERATED ALWAYS AS (extract(isodow FROM full_date) >= 6) STORED,
    is_month_end boolean GENERATED ALWAYS AS (extract(day FROM (full_date + 1)) = 1) STORED,
    source_system text NOT NULL,
    load_batch_id text NOT NULL REFERENCES audit.schema_migration(name) DEFERRABLE INITIALLY DEFERRED,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    record_hash text NOT NULL CHECK (record_hash ~ '^[a-f0-9]{64}$'),
    CHECK ((date_key IN (-1,0) AND full_date IS NULL AND session_type IS NULL AND previous_business_date_key IS NULL)
        OR (date_key > 0 AND full_date IS NOT NULL AND session_type IS NOT NULL
            AND date_key = extract(year FROM full_date)*10000 + extract(month FROM full_date)*100 + extract(day FROM full_date))),
    CHECK (previous_business_date_key IS NULL OR previous_business_date_key BETWEEN 1 AND date_key-1)
);

-- DDL and refresh run atomically under the migration lock.
DROP TRIGGER IF EXISTS date_type_zero ON dw.dim_date;

WITH days AS (
    SELECT date '2024-12-31' + i AS d
    FROM generate_series(0, date '2025-12-31' - date '2024-12-31') AS offsets(i)
), sessions AS (
    SELECT d, to_char(d, 'YYYYMMDD')::int AS k,
           CASE WHEN extract(isodow FROM d) >= 6
                  OR (extract(isodow FROM d) = 3 AND extract(day FROM d) BETWEEN 8 AND 14) THEN 'CLOSED'
               WHEN extract(isodow FROM d) = 5 AND extract(day FROM d) BETWEEN 22 AND 28 THEN 'HALF'
               ELSE 'FULL' END AS session_type
    FROM days
), members AS (
    SELECT k, d, session_type,
           max(k) FILTER (WHERE session_type <> 'CLOSED') OVER (
               ORDER BY d ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS previous_key
    FROM sessions
    UNION ALL VALUES (0,NULL::date,NULL::text,NULL::int), (-1,NULL,NULL,NULL)
)
INSERT INTO dw.dim_date
    (date_key, full_date, session_type, previous_business_date_key, source_system, load_batch_id, record_hash)
SELECT k, d, session_type, previous_key, CASE WHEN k > 0 THEN 'SYNTHETIC_CALENDAR_V1' ELSE 'WAREHOUSE' END,
       '008_synthetic_date_dimension.sql',
       encode(sha256(convert_to(concat_ws('|', k, session_type, previous_key), 'UTF8')), 'hex')
FROM members
ON CONFLICT (date_key) DO UPDATE SET
    session_type = EXCLUDED.session_type,
    previous_business_date_key = EXCLUDED.previous_business_date_key,
    source_system = EXCLUDED.source_system,
    load_batch_id = EXCLUDED.load_batch_id,
    record_hash = EXCLUDED.record_hash,
    updated_at = transaction_timestamp();

CREATE OR REPLACE FUNCTION dw.reject_date_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Date dimension members are Type 0 and immutable.';
END;
$$;
CREATE TRIGGER date_type_zero BEFORE UPDATE OR DELETE OR TRUNCATE ON dw.dim_date
    FOR EACH STATEMENT EXECUTE FUNCTION dw.reject_date_change();
