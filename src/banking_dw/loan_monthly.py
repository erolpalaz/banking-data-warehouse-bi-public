"""Publish month-end loan balances from reconciled daily source history."""

from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from .daily import DailyLoadError, payment_total_matches
from .loan import restructure_events


ACTIVITY = ("loan_installment", "loan_payment", "loan_payment_allocation")
CENT = Decimal("0.01")


def load_loan_monthly(conn, snapshot_id):
    snapshot_id = UUID(str(snapshot_id))
    with conn.transaction():
        if conn.execute("SHOW transaction_isolation").fetchone()[0] != "read committed":
            raise DailyLoadError("Monthly loan loads require READ COMMITTED isolation")
        target = conn.execute("""
            SELECT l.source_system,l.extract_date,d.date_key
            FROM audit.loan_dimension_load l JOIN dw.dim_date d ON d.full_date=l.extract_date
            WHERE l.snapshot_id=%s AND d.is_month_end
        """, (snapshot_id,)).fetchone()
        if target is None:
            raise DailyLoadError("Expected a published month-end loan dimension snapshot")
        system, day, date_key = target
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,610320))", (system,))
        prior = conn.execute("""
            SELECT matched_count FROM audit.loan_monthly_fact_load WHERE snapshot_id=%s
        """, (snapshot_id,)).fetchone()
        inputs = _inputs(conn, snapshot_id, system, day, prior is not None)
        history = _history(conn, inputs)
        loans = history["loan"]
        balances = _balances(loans, history, day)

        rows = []
        for (number, loan_id, loan_key, customer_key, product_key, branch_key, currency_key,
             matches_loan, rate, rate_date, rate_type) in conn.execute(
                _DIMENSIONS, (snapshot_id, system, day, date_key)):
            if not matches_loan or None in (loan_key, customer_key, product_key, branch_key, currency_key):
                raise DailyLoadError("DWH-004: Missing or conflicting historical loan dimension")
            if rate is None:
                raise DailyLoadError("REF-008: No eligible monthly loan MID rate within five calendar days")
            rows.append((date_key, loan_key, customer_key, product_key, branch_key, currency_key,
                         *balances[loan_id], rate, rate_date, rate_type, snapshot_id, number))
        if len(rows) != len(loans):
            raise DailyLoadError("REC-004: Monthly loan fact grain does not reconcile")
        if prior is not None:
            published = conn.execute("""
                SELECT snapshot_date_key,loan_key,customer_key,product_key,branch_key,currency_key,
                       loan_status,outstanding_principal_original,past_due_principal_original,days_past_due,
                       fx_rate_to_try,fx_rate_date_key,fx_rate_type_code,load_batch_id,source_record_no
                FROM dw.fact_loan_snapshot_monthly
                WHERE load_batch_id=%s AND accrued_interest_original IS NULL ORDER BY source_record_no
            """, (snapshot_id,)).fetchall()
            if prior[0] != len(rows) or published != rows:
                raise DailyLoadError("REC-004: Previously published loan rows or lineage differ")
        else:
            conn.execute("INSERT INTO audit.loan_monthly_fact_load VALUES (%s,%s)", (snapshot_id, len(rows)))
            with conn.cursor() as cur:
                cur.executemany("""
                    INSERT INTO audit.loan_monthly_fact_input (load_batch_id,input_snapshot_id) VALUES (%s,%s)
                """, [(snapshot_id, key) for key in inputs])
                cur.executemany("""
                    INSERT INTO dw.fact_loan_snapshot_monthly
                        (snapshot_date_key,loan_key,customer_key,product_key,branch_key,currency_key,
                         loan_status,outstanding_principal_original,past_due_principal_original,days_past_due,
                         fx_rate_to_try,fx_rate_date_key,fx_rate_type_code,load_batch_id,source_record_no)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, rows)
    return dict(snapshot_id=str(snapshot_id), status="REPLAYED" if prior else "LOADED",
                matched=len(rows), inserted=0 if prior else len(rows))


def _inputs(conn, snapshot_id, system, day, replay):
    rows = conn.execute("""
        WITH daily AS (
            SELECT snapshot_id,event_snapshot_id,extract_date FROM audit.loan_dimension_load
            WHERE source_system=%s AND extract_date<=%s
        ), needed AS (
            SELECT extract_date,'src_loan_status_event' AS dataset,event_snapshot_id AS pinned FROM daily
            UNION ALL
            SELECT extract_date,'src_loan',snapshot_id FROM daily WHERE snapshot_id=%s
            UNION ALL
            SELECT extract_date,'src_' || dataset,NULL FROM daily CROSS JOIN unnest(%s::text[]) AS dataset
        )
        SELECT n.extract_date,n.dataset,s.snapshot_id,s.row_count,
               g.raw_count,g.accepted_count,g.quarantined_count
        FROM needed n LEFT JOIN LATERAL (
            SELECT v.snapshot_id,v.row_count FROM audit.snapshot_inventory v
            WHERE v.source_system=%s AND v.source_extract_date=n.extract_date AND v.dataset_code=n.dataset
              AND v.status='SUCCEEDED' AND (n.pinned IS NULL OR v.snapshot_id=n.pinned)
              AND (NOT %s OR EXISTS (
                  SELECT 1 FROM audit.loan_monthly_fact_input i
                  WHERE i.load_batch_id=%s AND i.input_snapshot_id=v.snapshot_id
              ))
            ORDER BY v.revision DESC LIMIT 1
        ) s ON true
        LEFT JOIN audit.staging_run g ON g.snapshot_id=s.snapshot_id
        ORDER BY n.extract_date,n.dataset
    """, (system, day, snapshot_id, list(ACTIVITY), system, replay, snapshot_id)).fetchall()
    days = {row[0] for row in rows}
    if not days or len(days) != (day - min(days)).days + 1:
        raise DailyLoadError("REC-004: Daily loan history has a gap")
    inputs = {}
    for extract_day, dataset, key, count, raw, accepted, quarantined in rows:
        if key is None or count != raw or count != accepted or quarantined != 0:
            raise DailyLoadError(f"REC-004: Missing or unreconciled {dataset} input on {extract_day}")
        inputs[key] = (dataset.removeprefix("src_"), extract_day, count)
    if replay and conn.execute("""
        SELECT count(*) FROM audit.loan_monthly_fact_input WHERE load_batch_id=%s
    """, (snapshot_id,)).fetchone()[0] != len(inputs):
        raise DailyLoadError("REC-004: Published input lineage does not reconcile")
    return inputs


def _history(conn, inputs):
    fields = {
        "loan": "s.loan_id,s.disbursement_date,s.disbursed_principal,s.currency_code,s.loan_status",
        "loan_installment": "s.loan_id,s.installment_no,s.due_date,s.scheduled_principal,s.scheduled_interest",
        "loan_payment": "s.payment_id,s.loan_id,s.payment_date,s.payment_total,s.currency_code",
        "loan_payment_allocation": "s.payment_id,s.allocation_seq,s.installment_no,s.principal_paid,s.interest_paid,s.fee_paid",
        "loan_status_event": "s.loan_id,s.event_timestamp,s.event_type,s.principal_writeoff",
    }
    history = {}
    for table, columns in fields.items():
        keys = [key for key, (kind, _, _) in inputs.items() if kind == table]
        payload = "r.payload = (to_jsonb(s) - 'snapshot_id' - 'record_no')"
        if table == "loan_status_event":
            payload = """(r.payload - 'event_timestamp') =
                         (to_jsonb(s) - 'snapshot_id' - 'record_no' - 'event_timestamp')
                         AND s.event_timestamp=(r.payload->>'event_timestamp')::timestamptz
                         AND (s.event_timestamp AT TIME ZONE 'Europe/Istanbul')::date=v.source_extract_date"""
        counts = dict.fromkeys(keys, 0)
        history[table] = entries = []
        for key, matches, *values in conn.execute(f"""
            SELECT s.snapshot_id,({payload}) AND q.snapshot_id IS NULL,{columns}
            FROM stg.{table} s JOIN raw.source_record r USING (snapshot_id,record_no)
            JOIN audit.snapshot_inventory v ON v.snapshot_id=s.snapshot_id
            LEFT JOIN audit.quarantine_record q ON (q.snapshot_id,q.record_no)=(s.snapshot_id,s.record_no)
            WHERE s.snapshot_id=ANY(%s::uuid[])
        """, (keys,)):
            if not matches:
                raise DailyLoadError(f"REC-004: Staged {table} differs from raw or overlaps quarantine")
            counts[key] += 1
            entries.append((inputs[key][1], *values))
        if any(counts[key] != inputs[key][2] for key in keys):
            raise DailyLoadError(f"REC-004: {table} row count differs from the staging audit")
    return history


def _balances(loans, history, day):
    contracts = {loan_id: (issued, principal, currency, status)
                 for _, loan_id, issued, principal, currency, status in loans}
    schedule = defaultdict(dict)
    for extract, loan_id, number, due, principal, interest in history["loan_installment"]:
        contract = contracts.get(loan_id)
        if (contract is None or extract != contract[0] or due <= extract or number <= 0
                or number in schedule[loan_id] or principal <= 0 or interest < 0):
            raise DailyLoadError("LOA-005: Invalid or duplicate original installment")
        schedule[loan_id][number] = (due, principal, interest)

    payments = defaultdict(list)
    allocations = defaultdict(list)
    for extract, payment, sequence, installment, principal, interest, fee in history["loan_payment_allocation"]:
        allocations[payment].append((extract, sequence, installment, principal, interest, fee))
    seen = set()
    for extract, payment, loan_id, paid_on, total, currency in history["loan_payment"]:
        contract = contracts.get(loan_id)
        if (payment in seen or contract is None or currency != contract[2]
                or paid_on != extract or paid_on < contract[0] or total <= 0):
            raise DailyLoadError("REC-005: Duplicate payment or invalid loan, currency, date or amount")
        seen.add(payment)
        parts = sorted(allocations.pop(payment, []), key=lambda part: part[1])
        if not parts or not payment_total_matches(total, (p + i + f for _, _, _, p, i, f in parts)):
            raise DailyLoadError("REC-005: Payment total differs from its allocations")
        payments[loan_id].append((paid_on, parts))
    if allocations:
        raise DailyLoadError("REC-005: Allocation has no payment")

    ordered_events = sorted(history["loan_status_event"], key=lambda row: (row[1], row[2]))
    restructure_events([row[1:] for row in ordered_events], {},
                       {loan_id: contract[3] for loan_id, contract in contracts.items()})
    terminal_days = {}
    writeoffs = defaultdict(int)
    originations = {}
    for extract, loan_id, _, kind, loss in ordered_events:
        if kind == "DISBURSED":
            originations[loan_id] = extract
        if kind in ("CLOSED", "WRITE_OFF"):
            terminal_days[loan_id] = extract
            writeoffs[loan_id] += loss

    result = {}
    for loan_id, (issued, principal, _, status) in contracts.items():
        plan = schedule[loan_id]
        if not plan or sum(entry[1] for entry in plan.values()) != principal:
            raise DailyLoadError("REC-004: Scheduled principal differs from disbursement")
        if originations.get(loan_id) != issued:
            raise DailyLoadError("REC-004: Loan has no origination event")
        terminal_day = terminal_days.get(loan_id, day)

        remaining = dict(plan)
        for paid_on, parts in payments[loan_id]:
            if paid_on > terminal_day:
                raise DailyLoadError("REC-004: Payment follows terminal loan event")
            for sequence, (extract, actual, installment, p, i, f) in enumerate(parts, 1):
                if extract != paid_on or sequence != actual or installment not in remaining:
                    raise DailyLoadError("REC-005: Invalid allocation day, sequence or installment")
                due, unpaid_principal, unpaid_interest = remaining[installment]
                if (due > paid_on or min(p, i, f) < 0 or p + i + f <= 0
                        or p > unpaid_principal or i > unpaid_interest):
                    raise DailyLoadError("REC-005: Invalid or excessive installment allocation")
                remaining[installment] = (due, unpaid_principal - p, unpaid_interest - i)
        outstanding = sum(p for _, p, _ in remaining.values()) - writeoffs[loan_id]
        if (status == "ACTIVE" and outstanding <= 0) or (status != "ACTIVE" and outstanding != 0):
            raise DailyLoadError("REC-004: Principal, write-off and status do not reconcile")
        past_due = 0
        dpd = 0
        if status == "ACTIVE":
            for due, p, i in remaining.values():
                if due < day:
                    past_due += p
                    if p + i > CENT:
                        dpd = max(dpd, (day - due).days)
        result[loan_id] = (status, outstanding, past_due, dpd)
    return result


_DIMENSIONS = """
    WITH target AS (
        SELECT %s::uuid AS snapshot_id,%s::text AS source_system,%s::date AS day,%s::integer AS date_key
    )
    SELECT s.record_no,s.loan_id,l.loan_key,c.customer_key,p.product_key,b.branch_key,cc.currency_key,
           ROW(l.customer_id,l.product_code,l.servicing_branch_code,l.currency_code,
               l.disbursement_date,l.original_principal,l.maturity_date)
           IS NOT DISTINCT FROM
           ROW(s.customer_id,s.product_code,s.branch_code,s.currency_code,
               s.disbursement_date,s.disbursed_principal,s.maturity_date),
           fx.rate_to_try,fx.rate_date_key,fx.rate_type_code
    FROM target t JOIN stg.loan s USING (snapshot_id)
    LEFT JOIN dw.dim_loan l ON l.source_system=t.source_system AND l.loan_id=s.loan_id
      AND l.loan_key>0 AND t.day <@ daterange(l.effective_from,l.effective_to,'[)')
    LEFT JOIN dw.dim_customer c ON c.source_system=t.source_system AND c.customer_id=s.customer_id
      AND c.customer_key>0 AND t.day <@ daterange(c.effective_from,c.effective_to,'[)')
    LEFT JOIN dw.dim_product p ON p.source_system=t.source_system AND p.product_code=s.product_code
      AND p.product_key>0 AND t.day <@ daterange(p.effective_from,p.effective_to,'[)')
    LEFT JOIN dw.dim_branch b ON b.source_system=t.source_system AND b.branch_code=s.branch_code
      AND b.branch_key>0 AND t.day <@ daterange(b.effective_from,b.effective_to,'[)')
    LEFT JOIN dw.dim_currency cc ON cc.currency_code=s.currency_code AND cc.currency_key>0
    LEFT JOIN dw.fact_loan_snapshot_monthly f ON f.load_batch_id=t.snapshot_id AND f.source_record_no=s.record_no
    LEFT JOIN LATERAL (
        SELECT 1::numeric AS rate_to_try,t.date_key AS rate_date_key,NULL::text AS rate_type_code
        WHERE s.currency_code='TRY'
        UNION ALL
        (SELECT x.rate_to_try,x.rate_date_key,x.rate_type_code
         FROM dw.fact_fx_rate_daily x
         WHERE s.currency_code<>'TRY' AND x.currency_key=cc.currency_key AND x.rate_type_code='MID'
           AND x.rate_date_key BETWEEN to_char(t.day-5,'YYYYMMDD')::integer AND t.date_key
           AND (x.rate_date_key=t.date_key OR x.is_fallback_eligible)
           AND (f.loan_key IS NULL OR x.rate_date_key=f.fx_rate_date_key)
         ORDER BY x.rate_date_key DESC LIMIT 1)
    ) fx ON true
    ORDER BY s.record_no
"""
