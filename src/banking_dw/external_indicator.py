"""Publish reconciled macroeconomic and sector indicator revisions."""

from uuid import UUID


class ExternalIndicatorLoadError(ValueError):
    """A staged external observation extract cannot be published."""


_TABLES = {"src_macro_indicator": "macro_indicator", "src_sector_benchmark": "sector_benchmark"}


def load_external_indicators(conn, snapshot_id):
    snapshot_id = UUID(str(snapshot_id))
    with conn.transaction():
        if conn.execute("SHOW transaction_isolation").fetchone()[0] != "read committed":
            raise ExternalIndicatorLoadError("External indicator loads require READ COMMITTED isolation")
        conn.execute("SELECT pg_advisory_xact_lock(610323)")
        batch = conn.execute("""
            SELECT s.source_system,s.dataset_code,s.row_count,g.raw_count,g.accepted_count,g.quarantined_count,
                   a.matched_count,a.inserted_count
            FROM audit.snapshot_inventory s JOIN audit.staging_run g USING (snapshot_id)
            LEFT JOIN audit.external_indicator_fact_load a USING (snapshot_id)
            WHERE s.snapshot_id=%s AND s.status='SUCCEEDED'
              AND s.dataset_code IN ('src_macro_indicator','src_sector_benchmark')
        """, (snapshot_id,)).fetchone()
        if batch is None:
            raise ExternalIndicatorLoadError("Expected a completed external indicator staging run")
        source, dataset, expected, raw, accepted, quarantined, prior, prior_inserted = batch
        if quarantined or expected != raw or raw != accepted or prior not in (None, accepted):
            raise ExternalIndicatorLoadError("REC-001: External extract or prior load audit does not reconcile")

        rows = conn.execute(_RESOLVE.format(table=_TABLES[dataset]), (source, dataset, snapshot_id)).fetchall()
        if len(rows) != accepted:
            raise ExternalIndicatorLoadError("REC-001: Observation row count differs from the staging audit")
        pending = []
        retained = 0
        for raw_matches, metadata_matches, published, same_batch, fact_matches, *values in rows:
            if not raw_matches:
                raise ExternalIndicatorLoadError("REC-001: Staged observation differs from raw or overlaps quarantine")
            if not metadata_matches:
                raise ExternalIndicatorLoadError("REF-009: Missing date or indicator, mismatched unit or invalid revision/label")
            if published:
                if not fact_matches:
                    raise ExternalIndicatorLoadError("REF-009: Observation revision conflicts with the published value or lineage")
                retained += same_batch
            elif prior is not None:
                raise ExternalIndicatorLoadError("REC-001: Previously loaded observation is missing")
            else:
                pending.append((source, dataset, *values, snapshot_id))
        if prior is not None:
            if retained != prior_inserted:
                raise ExternalIndicatorLoadError("REC-001: Previously published observation lineage does not reconcile")
        else:
            conn.execute("""
                INSERT INTO audit.external_indicator_fact_load
                    (snapshot_id,source_system,dataset_code,matched_count,inserted_count)
                VALUES (%s,%s,%s,%s,%s)
            """, (snapshot_id, source, dataset, accepted, len(pending)))
            with conn.cursor() as cursor:
                cursor.executemany("""
                    INSERT INTO dw.fact_external_indicator_observation
                        (source_system,dataset_code,indicator_code,observation_date_key,revision_number,
                         indicator_key,publication_date_key,published_at,observation_value,unit_code,
                         source_label,source_record_no,load_batch_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, pending)
    return dict(snapshot_id=str(snapshot_id), status="REPLAYED" if prior is not None else "LOADED",
                matched=accepted, inserted=len(pending))


_RESOLVE = """
    WITH target AS (SELECT %s::text AS source_system,%s::text AS dataset_code,%s::uuid AS snapshot_id)
    SELECT s.record_no IS NOT NULL AND q.record_no IS NULL
           AND ROW(s.indicator_code,s.observation_date,s.revision_number,s.observation_value,
                   s.unit_code,s.source_label,s.published_at)
           IS NOT DISTINCT FROM
           ROW(r.payload->>'indicator_code',(r.payload->>'observation_date')::date,
               (r.payload->>'revision_number')::integer,(r.payload->>'observation_value')::numeric,
               r.payload->>'unit_code',r.payload->>'source_label',(r.payload->>'published_at')::timestamptz),
           obs.date_key IS NOT NULL AND pub.date_key IS NOT NULL AND i.indicator_key IS NOT NULL
           AND i.unit_code=s.unit_code AND s.revision_number>=0 AND btrim(s.source_label)<>''
           AND s.observation_value<>'NaN'::numeric,
           f.load_batch_id IS NOT NULL,f.load_batch_id=t.snapshot_id,
           ROW(f.indicator_key,f.publication_date_key,f.published_at,f.observation_value,f.unit_code,f.source_label)
           IS NOT DISTINCT FROM
           ROW(i.indicator_key,pub.date_key,s.published_at,s.observation_value,s.unit_code,s.source_label)
           AND (f.load_batch_id<>t.snapshot_id OR f.source_record_no=r.record_no),
           s.indicator_code,obs.date_key,s.revision_number,i.indicator_key,pub.date_key,s.published_at,
           s.observation_value,s.unit_code,s.source_label,r.record_no
    FROM target t JOIN raw.source_record r USING (snapshot_id)
    LEFT JOIN stg.{table} s USING (snapshot_id,record_no)
    LEFT JOIN audit.quarantine_record q USING (snapshot_id,record_no)
    LEFT JOIN dw.dim_date obs ON obs.full_date=s.observation_date AND obs.date_key>0
    LEFT JOIN dw.dim_date pub ON pub.full_date=(s.published_at AT TIME ZONE 'Europe/Istanbul')::date AND pub.date_key>0
    LEFT JOIN dw.dim_indicator i ON i.indicator_code=s.indicator_code AND i.indicator_key>0
      AND s.observation_date <@ daterange(i.effective_from,i.effective_to,'[)')
    LEFT JOIN dw.fact_external_indicator_observation f
      ON (f.source_system,f.dataset_code,f.indicator_code,f.observation_date_key,f.revision_number)
       = (t.source_system,t.dataset_code,s.indicator_code,obs.date_key,s.revision_number)
    ORDER BY r.record_no
"""
