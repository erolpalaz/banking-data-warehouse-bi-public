"""Publish reconciled synthetic loan payment allocations with row lineage."""

from collections import defaultdict
from uuid import UUID

from .daily import DailyLoadError, paired_inputs, payment_total_matches, staged_rows


_COLUMNS = """
    source_system,payment_id,allocation_seq,installment_no,payment_date_key,loan_key,
    customer_key,account_key,product_key,branch_key,channel_key,currency_key,source_transaction_id,
    principal_paid_original,interest_paid_original,fee_paid_original,fx_rate_to_try,fx_rate_date_key,
    fx_rate_type_code,load_batch_id,allocation_record_no,payment_snapshot_id,payment_record_no,
    installment_snapshot_id,installment_record_no
"""


def load_loan_payment_allocations(conn, payment_snapshot_id, allocation_snapshot_id):
    payment_snapshot_id = UUID(str(payment_snapshot_id))
    allocation_snapshot_id = UUID(str(allocation_snapshot_id))
    with conn.transaction():
        if conn.execute("SHOW transaction_isolation").fetchone()[0] != "read committed":
            raise DailyLoadError("Payment allocation loads require READ COMMITTED isolation")
        system, day, payment_count, allocation_count = paired_inputs(
            conn, payment_snapshot_id, "src_loan_payment",
            allocation_snapshot_id, "src_loan_payment_allocation"
        )
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,610321))", (system,))
        prior = conn.execute("""
            SELECT allocation_snapshot_id,payment_snapshot_id,matched_count
            FROM audit.loan_payment_allocation_fact_load WHERE source_system=%s AND extract_date=%s
        """, (system, day)).fetchone()
        if prior and prior[:2] != (allocation_snapshot_id, payment_snapshot_id):
            raise DailyLoadError("REC-005: A different payment extract pair was already published for this day")
        if conn.execute("""
            SELECT EXISTS (SELECT 1 FROM audit.quarantine_record WHERE snapshot_id IN (%s,%s))
        """, (payment_snapshot_id, allocation_snapshot_id)).fetchone()[0]:
            raise DailyLoadError("REC-005: Payment input overlaps quarantine")

        payments = staged_rows(conn, "loan_payment", "payment_id,payment_date,payment_total,source_transaction_id",
                               "payment_id", payment_snapshot_id, payment_count)
        allocations = staged_rows(conn, "loan_payment_allocation",
                                  "payment_id,allocation_seq,installment_no,principal_paid,interest_paid,fee_paid",
                                  "payment_id,allocation_seq", allocation_snapshot_id, allocation_count)
        _reconcile(payments, allocations, day)

        rows = []
        for dimensions, transaction_matches, schedule_matches, duplicate_payment, has_rate, *values in conn.execute(
                _RESOLVE, (system, day, payment_snapshot_id, allocation_snapshot_id)):
            if duplicate_payment:
                raise DailyLoadError("REC-005: Payment ID was published on another day")
            if not dimensions:
                raise DailyLoadError("DWH-004: Missing payment-date dimension or invalid loan currency")
            if not transaction_matches:
                raise DailyLoadError("LOA-008: Source transaction is missing or does not match the payment")
            if not schedule_matches:
                raise DailyLoadError("LOA-008: Installment is missing, unreconciled, not due or overpaid")
            if not has_rate:
                raise DailyLoadError("REF-008: No eligible payment MID rate within five calendar days")
            rows.append(tuple(values))
        if len(rows) != allocation_count:
            raise DailyLoadError("REC-005: Resolved allocation count differs from the staging audit")

        if prior:
            stored = conn.execute(f"""
                SELECT {_COLUMNS} FROM dw.fact_loan_payment_allocation
                WHERE load_batch_id=%s ORDER BY allocation_record_no
            """, (allocation_snapshot_id,)).fetchall()
            if prior[2] != len(rows) or stored != rows:
                raise DailyLoadError("REC-005: Published allocations or lineage differ")
        else:
            conn.execute("""
                INSERT INTO audit.loan_payment_allocation_fact_load
                    (allocation_snapshot_id,payment_snapshot_id,source_system,extract_date,matched_count)
                VALUES (%s,%s,%s,%s,%s)
            """, (allocation_snapshot_id, payment_snapshot_id, system, day, len(rows)))
            with conn.cursor() as cur:
                placeholders = ",".join(["%s"] * 25)
                cur.executemany(f"""
                    INSERT INTO dw.fact_loan_payment_allocation ({_COLUMNS}) VALUES ({placeholders})
                """, rows)

    return dict(status="REPLAYED" if prior else "LOADED", payments=payment_count,
                matched=len(rows), inserted=0 if prior else len(rows))


def _reconcile(payments, allocations, day):
    parts = defaultdict(list)
    for payment_id, seq, installment, principal, interest, fee in allocations:
        if (seq != len(parts[payment_id]) + 1 or installment <= 0
                or min(principal, interest, fee) < 0 or principal + interest + fee <= 0):
            raise DailyLoadError("REC-005: Invalid allocation sequence, installment or amount")
        parts[payment_id].append(principal + interest + fee)
    transaction_ids = set()
    for payment_id, payment_day, total, transaction_id in payments:
        amounts = parts.pop(payment_id, [])
        if payment_day != day or total <= 0 or not amounts or not payment_total_matches(total, amounts):
            raise DailyLoadError("REC-005: Payment date or total does not reconcile with its allocations")
        if transaction_id is not None:
            if transaction_id in transaction_ids:
                raise DailyLoadError("LOA-008: Source transaction is linked to more than one payment")
            transaction_ids.add(transaction_id)
    if parts:
        raise DailyLoadError("REC-005: Allocation has no payment")


_RESOLVE = """
    WITH target AS (
        SELECT %s::text AS source_system,%s::date AS day,%s::uuid AS payment_snapshot_id,
               %s::uuid AS allocation_snapshot_id
    )
    SELECT d.date_key IS NOT NULL AND l.loan_key IS NOT NULL AND l.currency_code=p.currency_code
           AND c.customer_key IS NOT NULL AND pr.product_key IS NOT NULL AND b.branch_key IS NOT NULL
           AND ch.channel_key IS NOT NULL AND cc.currency_key IS NOT NULL,
           p.source_transaction_id IS NULL OR
               (tx.transaction_status_code='SUCCESS' AND tx.transaction_date_key=d.date_key
                AND tx.customer_key=c.customer_key AND tx.currency_key=cc.currency_key
                AND tx.account_key IS NOT NULL AND tx.amount_original=p.payment_total
                AND NOT EXISTS (
                    SELECT 1 FROM dw.fact_loan_payment_allocation other
                    WHERE other.source_system=t.source_system AND other.source_transaction_id=p.source_transaction_id
                      AND other.payment_id<>p.payment_id
                )),
           i.record_no IS NOT NULL AND i.due_date<=t.day AND sg.raw_count=si.row_count
           AND sg.accepted_count=si.row_count AND sg.quarantined_count=0 AND q.record_no IS NULL
           AND ir.payload=(to_jsonb(i)-'snapshot_id'-'record_no')
           AND (f.loan_key IS NOT NULL OR (
               sum(a.principal_paid) OVER installment + paid.principal <= i.scheduled_principal
               AND sum(a.interest_paid) OVER installment + paid.interest <= i.scheduled_interest
           )),
           EXISTS (
               SELECT 1 FROM dw.fact_loan_payment_allocation old
               WHERE old.source_system=t.source_system AND old.payment_id=p.payment_id
                 AND old.load_batch_id<>t.allocation_snapshot_id
           ), fx.rate_to_try IS NOT NULL,
           t.source_system,p.payment_id,a.allocation_seq,a.installment_no,d.date_key,l.loan_key,
           c.customer_key,tx.account_key,pr.product_key,b.branch_key,ch.channel_key,cc.currency_key,
           p.source_transaction_id,a.principal_paid,a.interest_paid,a.fee_paid,
           fx.rate_to_try,fx.rate_date_key,fx.rate_type_code,t.allocation_snapshot_id,a.record_no,
           t.payment_snapshot_id,p.record_no,i.snapshot_id,i.record_no
    FROM target t
    JOIN stg.loan_payment_allocation a ON a.snapshot_id=t.allocation_snapshot_id
    JOIN stg.loan_payment p ON p.snapshot_id=t.payment_snapshot_id AND p.payment_id=a.payment_id
    LEFT JOIN dw.dim_date d ON d.full_date=t.day AND d.date_key>0
    LEFT JOIN dw.dim_loan l ON l.source_system=t.source_system AND l.loan_id=p.loan_id
      AND l.loan_key>0 AND l.disbursement_date<=t.day AND t.day <@ daterange(l.effective_from,l.effective_to,'[)')
    LEFT JOIN dw.dim_customer c ON c.source_system=t.source_system AND c.customer_id=l.customer_id
      AND c.customer_key>0 AND t.day <@ daterange(c.effective_from,c.effective_to,'[)')
    LEFT JOIN dw.dim_product pr ON pr.source_system=t.source_system AND pr.product_code=l.product_code
      AND pr.product_key>0 AND t.day <@ daterange(pr.effective_from,pr.effective_to,'[)')
    LEFT JOIN dw.dim_branch b ON b.source_system=t.source_system AND b.branch_code=l.servicing_branch_code
      AND b.branch_key>0 AND t.day <@ daterange(b.effective_from,b.effective_to,'[)')
    LEFT JOIN dw.dim_channel ch ON ch.source_system=t.source_system AND ch.channel_code=p.channel_code
      AND ch.channel_key>0 AND t.day <@ daterange(ch.effective_from,ch.effective_to,'[)')
    LEFT JOIN dw.dim_currency cc ON cc.currency_code=p.currency_code AND cc.currency_key>0
    LEFT JOIN dw.fact_transaction tx ON tx.source_system=t.source_system AND tx.transaction_id=p.source_transaction_id
    LEFT JOIN dw.fact_loan_payment_allocation f
      ON f.load_batch_id=t.allocation_snapshot_id AND f.allocation_record_no=a.record_no
    LEFT JOIN LATERAL (
        SELECT v.snapshot_id,v.row_count FROM audit.snapshot_inventory v
        WHERE v.source_system=t.source_system AND v.source_extract_date=l.disbursement_date
          AND v.dataset_code='src_loan_installment' AND v.status='SUCCEEDED'
          AND (f.loan_key IS NULL OR f.installment_snapshot_id=v.snapshot_id)
        ORDER BY v.revision DESC LIMIT 1
    ) si ON true
    LEFT JOIN audit.staging_run sg ON sg.snapshot_id=si.snapshot_id
    LEFT JOIN stg.loan_installment i ON i.snapshot_id=si.snapshot_id AND i.loan_id=p.loan_id
      AND i.installment_no=a.installment_no
    LEFT JOIN raw.source_record ir ON (ir.snapshot_id,ir.record_no)=(i.snapshot_id,i.record_no)
    LEFT JOIN audit.quarantine_record q ON (q.snapshot_id,q.record_no)=(i.snapshot_id,i.record_no)
    LEFT JOIN LATERAL (
        SELECT coalesce(sum(old.principal_paid_original),0) AS principal,
               coalesce(sum(old.interest_paid_original),0) AS interest
        FROM dw.fact_loan_payment_allocation old JOIN dw.dim_loan booked USING (loan_key)
        WHERE old.source_system=t.source_system AND booked.loan_id=p.loan_id
          AND old.installment_no=a.installment_no AND old.load_batch_id<>t.allocation_snapshot_id
    ) paid ON true
    LEFT JOIN LATERAL (
        SELECT 1::numeric AS rate_to_try,d.date_key AS rate_date_key,NULL::text AS rate_type_code
        WHERE p.currency_code='TRY'
        UNION ALL
        (SELECT x.rate_to_try,x.rate_date_key,x.rate_type_code
         FROM dw.fact_fx_rate_daily x
         WHERE p.currency_code<>'TRY' AND x.currency_key=cc.currency_key AND x.rate_type_code='MID'
           AND x.rate_date_key BETWEEN to_char(t.day-5,'YYYYMMDD')::integer AND d.date_key
           AND (x.rate_date_key=d.date_key OR x.is_fallback_eligible)
           AND (f.loan_key IS NULL OR x.rate_date_key=f.fx_rate_date_key)
         ORDER BY x.rate_date_key DESC LIMIT 1)
    ) fx ON true
    WINDOW installment AS (PARTITION BY p.loan_id,a.installment_no)
    ORDER BY a.record_no
"""
