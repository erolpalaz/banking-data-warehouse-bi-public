"""Load account and servicing-branch snapshots at their shared observation date."""

import hashlib
from datetime import date, timedelta
from typing import NamedTuple

from .daily import DailyLoadError, assignment_state, encoded, paired_inputs, staged_rows


class CurrentAccount(NamedTuple):
    key: int
    opened: date
    currency: str
    closed: date | None
    technical: bool
    fingerprint: str


def load_account(conn, snapshot_id, branch_snapshot_id):
    with conn.transaction():
        system, day, master_count, history_count = paired_inputs(
            conn, snapshot_id, "src_account", branch_snapshot_id, "src_account_branch_history"
        )
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,610308))", (system,))
        prior = conn.execute("""
            SELECT matched_count FROM audit.account_dimension_load WHERE snapshot_id=%s AND branch_snapshot_id=%s
        """, (snapshot_id, branch_snapshot_id)).fetchone()
        if prior is not None:
            return dict(status="REPLAYED", matched=prior[0], inserted=0, closed=0, corrected_accounts=0)
        latest = conn.execute("""
            SELECT extract_date,branch_history_hash FROM audit.account_dimension_load
            WHERE source_system=%s ORDER BY extract_date DESC LIMIT 1
        """, (system,)).fetchone()
        if day == date.max or (latest and day != latest[0] + timedelta(days=1)):
            raise DailyLoadError("Account extracts must advance one day at a time; historical revisions need review")

        accounts = staged_rows(conn, "account", "account_id,opened_at,closed_at,account_status,customer_id,"
                               "currency_code,product_code,is_technical", "account_id", snapshot_id, master_count)
        periods = staged_rows(conn, "account_branch_history", "account_id,valid_from,valid_to,branch_code",
                              "account_id,valid_from", branch_snapshot_id, history_count)
        bounds = {aid: (opened, closed) for aid, opened, closed, *_ in accounts}
        branches, history_hash, projected = assignment_state(bounds, periods, day)
        if latest and projected != latest[1]:
            raise DailyLoadError("Branch assignments rewrite previously published account history")
        existing = {aid: CurrentAccount(*fields) for aid, *fields in conn.execute("""
            SELECT account_id,account_key,open_date,currency_code,close_date,is_technical_account,record_hash
            FROM dw.dim_account WHERE source_system=%s AND account_key>0 AND is_current
        """, (system,))}
        if existing.keys() - bounds.keys():
            raise DailyLoadError("Daily extract omitted an existing account")
        inserts, closures, corrections = [], [], []
        for aid, opened, closed, status, owner, currency, product, technical in accounts:
            old = existing.get(aid)
            if opened > day or (closed is not None and not opened < closed <= day):
                raise DailyLoadError("Invalid opening or closing date")
            if (status == "CLOSED") != (closed is not None):
                raise DailyLoadError("Account status differs from its closing date")
            if old and (old.opened != opened or old.currency != currency):
                raise DailyLoadError("Opening date and contract currency are fixed")
            if old and old.closed is not None and closed != old.closed:
                raise DailyLoadError("Previously published closure cannot be changed")
            if old and old.technical != technical:
                corrections.append((technical, snapshot_id, system, aid))
            branch = branches.get(aid)
            fingerprint = hashlib.sha256(encoded((owner, product, status, closed.isoformat() if closed else None,
                                                  branch))).hexdigest()
            if old and old.fingerprint == fingerprint:
                continue
            if old:
                closures.append((day, snapshot_id, old.key))
            inserts.append((system, aid, owner, opened, closed, currency, product, status, branch, technical,
                            day, snapshot_id, snapshot_id, fingerprint))

        with conn.cursor() as cur:
            cur.executemany("""
                UPDATE dw.dim_account SET is_technical_account=%s,last_batch_id=%s,updated_at=transaction_timestamp()
                WHERE source_system=%s AND account_id=%s AND account_key>0
            """, corrections)
            cur.executemany("""
                UPDATE dw.dim_account SET effective_to=%s,last_batch_id=%s,updated_at=transaction_timestamp()
                WHERE account_key=%s
            """, closures)
            cur.executemany("""
                INSERT INTO dw.dim_account
                    (source_system,account_id,customer_id,open_date,close_date,currency_code,product_code,account_status,
                     servicing_branch_code,is_technical_account,effective_from,effective_to,load_batch_id,last_batch_id,record_hash)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,date '9999-12-31',%s,%s,%s)
            """, inserts)
        conn.execute("""
            INSERT INTO audit.account_dimension_load
                (snapshot_id,branch_snapshot_id,source_system,extract_date,matched_count,inserted_count,closed_count,
                 corrected_accounts,branch_history_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (snapshot_id, branch_snapshot_id, system, day, master_count, len(inserts), len(closures),
              len(corrections), history_hash))
    return dict(status="LOADED", matched=master_count, inserted=len(inserts), closed=len(closures),
                corrected_accounts=len(corrections))
