"""Record synthetic mart publication decisions against scheduled extracts."""

from calendar import monthrange
from datetime import date
from decimal import Decimal
from uuid import UUID

from psycopg.types.json import Jsonb


PRODUCT = "mart_sector_context_monthly"
MACRO = "src_macro_indicator"
SECTOR = "src_sector_benchmark"
# Generic contract, SCD, fact and reconciliation controls apply to each feed.
REQUIRED = ("CON-001", "CON-002", "CON-003", "DWH-001", "DWH-002", "DWH-003",
            "DWH-004", "REC-001", "REC-006", "REF-009", "FRE-004")
CHANNEL_PRODUCT = "mart_channel_adoption_monthly"
CHANNEL_FEEDS = {
    "transaction": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-003", "DWH-004",
                    "DWH-005", "REC-003", "REC-006", "FRE-002",
                    "TRX-001", "TRX-002", "TRX-003", "TRX-004", "TRX-005", "TRX-006", "TRX-008", "TRX-009"),
    "channel": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-001", "DWH-002", "REF-003"),
    "transaction_type": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-001", "DWH-002", "REF-004"),
    "fx_rate": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-003", "DWH-004",
                "REF-005", "REF-006", "REF-007", "REF-008"),
    "customer_segment_history": ("CON-001", "CON-002", "CON-003", "REC-001", "CUS-005"),
}
CUSTOMER_ACTIVITY_PRODUCT = "mart_customer_activity_monthly"
CUSTOMER_ACTIVITY_FEEDS = {
    "transaction": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-003", "DWH-004",
                    "REC-003", "REC-006", "FRE-002",
                    "TRX-001", "TRX-002", "TRX-003", "TRX-006", "TRX-007", "TRX-009"),
    "customer": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-001", "DWH-002",
                 "CUS-001", "CUS-002", "CUS-003", "CUS-004"),
    "customer_segment_history": CHANNEL_FEEDS["customer_segment_history"],
    "account": ("CON-001", "CON-002", "CON-003", "REC-001", "DWH-001", "DWH-002", "ACC-002"),
    "transaction_type": CHANNEL_FEEDS["transaction_type"],
}
PORTFOLIO_PRODUCT = "mart_portfolio_quality_monthly"
_EXTRACT_RULES = ("CON-001", "CON-002", "CON-003", "REC-001")
PORTFOLIO_FEEDS = {
    "loan": _EXTRACT_RULES + ("DWH-001", "DWH-002", "DWH-003", "DWH-004", "DWH-005", "DWH-006",
                              "DWH-007", "LOA-001", "LOA-002", "LOA-003", "LOA-004", "LOA-010",
                              "LOA-011", "FRE-003", "REC-004", "REC-006"),
    "loan_installment": _EXTRACT_RULES + ("LOA-005", "LOA-006"),
    "loan_payment": _EXTRACT_RULES + ("LOA-009",),
    "loan_payment_allocation": _EXTRACT_RULES + ("DWH-003", "DWH-004", "LOA-007", "LOA-008", "REC-005"),
    "customer_segment_history": CHANNEL_FEEDS["customer_segment_history"],
    "fx_rate": CHANNEL_FEEDS["fx_rate"],
}
EXECUTIVE_PRODUCT = "mart_executive_kpi_monthly"
EXECUTIVE_FEEDS = {
    "daily_account_balance": _EXTRACT_RULES + ("DWH-003", "DWH-004", "DWH-005",
                                               "FRE-001", "REC-002", "REC-006"),
    "loan": _EXTRACT_RULES + ("DWH-003", "DWH-004", "DWH-005", "FRE-003", "REC-004", "REC-006"),
    "fx_rate": CHANNEL_FEEDS["fx_rate"],
}
BRANCH_PRODUCT = "mart_branch_performance_monthly"
BRANCH_FEEDS = {
    **EXECUTIVE_FEEDS,
    "branch": _EXTRACT_RULES + ("DWH-001", "DWH-002", "REF-002"),
    "account": _EXTRACT_RULES + ("ACC-001", "ACC-008"),
    "account_branch_history": _EXTRACT_RULES + ("ACC-007",),
}


_EVIDENCE = """
WITH expected AS (
    SELECT * FROM unnest(%s::text[], %s::text[], %s::date[]) AS e(dataset, source, extract_date)
), rules AS (
    SELECT DISTINCT ON (rule_code) rule_code, dq_rule_key, rule_version, affected_products, target_dataset
    FROM dw.dim_dq_rule WHERE dq_rule_key > 0 ORDER BY rule_code, rule_version DESC
), required AS (
    SELECT dataset, jsonb_array_elements_text(codes) AS rule_code
    FROM jsonb_each(%s::jsonb) AS mandatory(dataset, codes)
    UNION
    SELECT e.dataset, r.rule_code FROM expected e CROSS JOIN rules r
    WHERE {scope}
), selected AS (
    SELECT e.*, p.pipeline_run_id, p.revision, p.status, s.snapshot_id, s.row_count
    FROM expected e
    LEFT JOIN LATERAL (
        SELECT p.pipeline_run_id, p.revision, p.status FROM audit.pipeline_run p
        WHERE (dataset_code,source_system,source_extract_date)=(e.dataset,e.source,e.extract_date)
          AND (status='SUCCEEDED' OR (status IN ('RUNNING','FAILED') AND revision=(
              SELECT coalesce(max(previous.revision),0)+1 FROM raw.snapshot previous
              WHERE (previous.dataset_code,previous.source_system,previous.source_extract_date)
                    =(e.dataset,e.source,e.extract_date))))
        ORDER BY revision DESC, started_at DESC, pipeline_run_id DESC LIMIT 1
    ) p ON true
    LEFT JOIN raw.snapshot s USING (pipeline_run_id)
)
SELECT e.dataset, e.pipeline_run_id, e.revision, e.snapshot_id,
       coalesce(e.status='SUCCEEDED' AND l.matched_count=e.row_count AND ({row_count}), false),
       required.rule_code, r.rule_version, f.status, f.records_evaluated, f.records_failed,
       f.severity_weight, f.run_date_key, {discrepancy}
FROM selected e JOIN required USING (dataset)
{loads}
LEFT JOIN rules r ON r.rule_code=required.rule_code
LEFT JOIN dw.fact_data_quality_result f ON f.pipeline_run_id=e.pipeline_run_id
    AND f.dq_rule_key=r.dq_rule_key AND f.run_date_key<=%s
ORDER BY e.dataset, required.rule_code
"""

_SECTOR_EVIDENCE = _EVIDENCE.format(
    scope="""(r.target_dataset NOT IN ('src_macro_indicator','src_sector_benchmark')
              OR r.target_dataset=e.dataset)
             AND (%s = ANY(r.affected_products) OR
                  ('dependent_domain_marts' = ANY(r.affected_products) AND r.target_dataset IN
                   ('incoming_datasets','raw_records','scd_type_2_dimensions','all_facts','raw_to_staging','fact_to_mart')))""",
    discrepancy="false",
    row_count="e.row_count>0",
    loads="LEFT JOIN audit.external_indicator_fact_load l USING (snapshot_id)",
)

_TRANSACTION_EVIDENCE = _EVIDENCE.format(
    scope="""%s = ANY(r.affected_products) AND
             (r.target_dataset=e.dataset OR
              (e.dataset='src_transaction' AND left(r.target_dataset,4)<>'src_'))""",
    discrepancy="""e.dataset='src_transaction' AND required.rule_code='REC-003'
                   AND EXISTS (SELECT 1 FROM audit.transaction_discrepancy d WHERE d.snapshot_id=e.snapshot_id)""",
    row_count="e.row_count>0",
    loads="""LEFT JOIN LATERAL (
        SELECT matched_count FROM audit.transaction_fact_load
        WHERE e.dataset='src_transaction' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT matched_count FROM audit.channel_dimension_load
        WHERE e.dataset='src_channel' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT matched_count FROM audit.transaction_type_dimension_load
        WHERE e.dataset='src_transaction_type' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT matched_count FROM audit.fx_rate_fact_load
        WHERE e.dataset='src_fx_rate' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT g.accepted_count FROM audit.customer_dimension_load c
        JOIN audit.staging_run g ON g.snapshot_id=c.segment_snapshot_id
        WHERE e.dataset='src_customer_segment_history' AND c.segment_snapshot_id=e.snapshot_id
        UNION ALL SELECT c.matched_count FROM audit.customer_dimension_load c
        JOIN raw.snapshot segment ON segment.snapshot_id=c.segment_snapshot_id
        JOIN expected segment_request ON
            (segment_request.dataset, segment_request.source, segment_request.extract_date) =
            (segment.dataset_code, segment.source_system, segment.source_extract_date)
        WHERE e.dataset='src_customer' AND c.snapshot_id=e.snapshot_id
          AND NOT EXISTS (
              SELECT 1 FROM raw.snapshot newer
              WHERE (newer.dataset_code, newer.source_system, newer.source_extract_date) =
                    (segment.dataset_code, segment.source_system, segment.source_extract_date)
                AND newer.revision > segment.revision
          )
        UNION ALL SELECT matched_count FROM audit.account_dimension_load
        WHERE e.dataset='src_account' AND snapshot_id=e.snapshot_id
    ) l ON true""",
)

_PORTFOLIO_EVIDENCE = _EVIDENCE.format(
    scope="""%s = ANY(r.affected_products) AND
             (r.target_dataset=e.dataset OR
              (e.dataset='src_loan_payment_allocation' AND r.target_dataset='payment_to_allocation_fact') OR
              (e.dataset='src_loan' AND left(r.target_dataset,4)<>'src_'
               AND r.target_dataset<>'payment_to_allocation_fact'))""",
    discrepancy="""(e.dataset='src_loan' AND required.rule_code='REC-004'
                    AND EXISTS (SELECT 1 FROM audit.loan_principal_discrepancy d WHERE d.snapshot_id=e.snapshot_id))
                 OR (e.dataset='src_loan_payment_allocation' AND required.rule_code='REC-005'
                    AND EXISTS (SELECT 1 FROM audit.payment_allocation_discrepancy d
                                WHERE d.allocation_snapshot_id=e.snapshot_id))""",
    row_count="""e.row_count>0 OR e.dataset IN
                 ('src_loan_installment','src_loan_payment','src_loan_payment_allocation')""",
    loads="""LEFT JOIN selected closing ON closing.dataset='src_loan'
    LEFT JOIN selected payment ON payment.dataset='src_loan_payment'
    LEFT JOIN selected allocation ON allocation.dataset='src_loan_payment_allocation'
    LEFT JOIN audit.loan_payment_allocation_fact_load pair
      ON (pair.payment_snapshot_id,pair.allocation_snapshot_id)=(payment.snapshot_id,allocation.snapshot_id)
    LEFT JOIN LATERAL (
        SELECT matched_count FROM audit.loan_monthly_fact_load
        WHERE e.dataset='src_loan' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT g.accepted_count FROM audit.loan_monthly_fact_input i
        JOIN audit.staging_run g ON g.snapshot_id=i.input_snapshot_id
        WHERE i.load_batch_id=closing.snapshot_id AND i.input_snapshot_id=e.snapshot_id
          AND (e.dataset='src_loan_installment' OR (e.dataset='src_loan_payment' AND pair.payment_snapshot_id IS NOT NULL))
        UNION ALL SELECT pair.matched_count FROM audit.loan_monthly_fact_input i
        WHERE e.dataset='src_loan_payment_allocation' AND pair.allocation_snapshot_id=e.snapshot_id
          AND i.load_batch_id=closing.snapshot_id AND i.input_snapshot_id=e.snapshot_id
        UNION ALL SELECT g.accepted_count FROM audit.customer_dimension_load c
        JOIN audit.staging_run g ON g.snapshot_id=c.segment_snapshot_id
        WHERE e.dataset='src_customer_segment_history' AND c.segment_snapshot_id=e.snapshot_id
        UNION ALL SELECT matched_count FROM audit.fx_rate_fact_load
        WHERE e.dataset='src_fx_rate' AND snapshot_id=e.snapshot_id
    ) l ON true""",
)


_EXECUTIVE_SCOPE = """%s = ANY(r.affected_products) AND
             (r.target_dataset=e.dataset OR
              (e.dataset='src_daily_account_balance' AND r.target_dataset IN
               ('balance_source_to_fact','fact_account_balance_daily','mart_executive_kpi_monthly')) OR
              (e.dataset='src_loan' AND r.target_dataset IN
               ('loan_source_to_snapshot','fact_loan_snapshot_monthly','mart_portfolio_quality_monthly',
                'mart_executive_kpi_monthly')))"""
_MONTHLY_DISCREPANCY = """(required.rule_code='REC-002' AND EXISTS (
                       SELECT 1 FROM audit.account_balance_discrepancy d WHERE d.snapshot_id=e.snapshot_id))
                   OR (required.rule_code='REC-004' AND EXISTS (
                       SELECT 1 FROM audit.loan_principal_discrepancy d WHERE d.snapshot_id=e.snapshot_id))"""
_MONTHLY_LOADS = """LEFT JOIN expected fx_request ON fx_request.dataset='src_fx_rate'
    {joins}
    LEFT JOIN LATERAL (
        SELECT l.matched_count FROM audit.account_balance_fact_load l
        WHERE e.dataset='src_daily_account_balance' AND l.snapshot_id=e.snapshot_id
          AND NOT EXISTS (
              SELECT 1 FROM stg.daily_account_balance b
              WHERE b.snapshot_id=e.snapshot_id AND b.balance_date<>e.extract_date)
        UNION ALL SELECT matched_count FROM audit.loan_monthly_fact_load
        WHERE e.dataset='src_loan' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT matched_count FROM audit.fx_rate_fact_load
        WHERE e.dataset='src_fx_rate' AND snapshot_id=e.snapshot_id
        {extra_loads}
    ) l ON NOT EXISTS (
        SELECT 1
        FROM (
            SELECT fx_rate_date_key, currency_key, fx_rate_type_code
            FROM dw.fact_account_balance_daily
            WHERE e.dataset='src_daily_account_balance' AND load_batch_id=e.snapshot_id
            UNION ALL
            SELECT fx_rate_date_key, currency_key, fx_rate_type_code
            FROM dw.fact_loan_snapshot_monthly
            WHERE e.dataset='src_loan' AND load_batch_id=e.snapshot_id
        ) used
        JOIN dw.dim_currency currency USING (currency_key)
        LEFT JOIN dw.fact_fx_rate_daily rate
          ON (rate.rate_date_key, rate.currency_key, rate.rate_type_code) =
             (used.fx_rate_date_key, used.currency_key, used.fx_rate_type_code)
        LEFT JOIN raw.snapshot origin ON origin.snapshot_id=rate.load_batch_id
        WHERE currency.currency_code<>'TRY'
          AND (origin.source_system IS DISTINCT FROM fx_request.source
               OR origin.source_extract_date>fx_request.extract_date)
    )"""

_EXECUTIVE_EVIDENCE = _EVIDENCE.format(
    scope=_EXECUTIVE_SCOPE, discrepancy=_MONTHLY_DISCREPANCY,
    row_count="e.row_count>0", loads=_MONTHLY_LOADS.format(joins="", extra_loads=""),
)

_BRANCH_EVIDENCE = _EVIDENCE.format(
    scope="""%s = ANY(r.affected_products) AND (
        r.target_dataset=e.dataset
        OR (e.dataset='src_daily_account_balance' AND r.target_dataset IN
            ('balance_source_to_fact','fact_account_balance_daily','mart_branch_performance_monthly'))
        OR (e.dataset='src_loan' AND r.target_dataset IN
            ('loan_source_to_snapshot','fact_loan_snapshot_monthly','mart_branch_performance_monthly'))
        OR (e.dataset='src_branch' AND r.target_dataset='dim_branch')
        OR (e.dataset='src_account' AND r.target_dataset='dim_account'))""",
    row_count="e.row_count>0",
    loads=_MONTHLY_LOADS.format(
        joins="""LEFT JOIN selected account ON account.dataset='src_account'
    LEFT JOIN selected history ON history.dataset='src_account_branch_history'
    LEFT JOIN audit.account_dimension_load account_load
      ON (account_load.snapshot_id, account_load.branch_snapshot_id)=(account.snapshot_id, history.snapshot_id)""",
        extra_loads="""UNION ALL SELECT matched_count FROM audit.branch_dimension_load
        WHERE e.dataset='src_branch' AND snapshot_id=e.snapshot_id
        UNION ALL SELECT account_load.matched_count WHERE e.dataset='src_account'
          AND account_load.snapshot_id IS NOT NULL
        UNION ALL SELECT g.accepted_count FROM audit.staging_run g
        WHERE e.dataset='src_account_branch_history' AND g.snapshot_id=account_load.branch_snapshot_id""",
    ),
    discrepancy=_MONTHLY_DISCREPANCY + """
    OR (e.dataset='src_branch' AND required.rule_code='REF-002' AND EXISTS (
        SELECT 1 FROM (
            SELECT f.branch_key, h.branch_code, b.balance_date AS close_date
            FROM selected closing
            JOIN dw.fact_account_balance_daily f ON f.load_batch_id=closing.snapshot_id
            JOIN stg.daily_account_balance b ON (b.snapshot_id,b.record_no)=(f.load_batch_id,f.source_record_no)
            LEFT JOIN stg.account_branch_history h ON h.snapshot_id=account_load.branch_snapshot_id
              AND h.account_id=b.account_id AND b.balance_date <@ daterange(h.valid_from,h.valid_to,'[)')
            WHERE closing.dataset='src_daily_account_balance'
            UNION ALL
            SELECT f.branch_key, s.branch_code, closing.extract_date
            FROM selected closing
            JOIN dw.fact_loan_snapshot_monthly f ON f.load_batch_id=closing.snapshot_id
            JOIN stg.loan s ON (s.snapshot_id,s.record_no)=(f.load_batch_id,f.source_record_no)
            WHERE closing.dataset='src_loan'
        ) used
        WHERE NOT EXISTS (
            SELECT 1 FROM dw.dim_branch b
            JOIN stg.branch s ON s.snapshot_id=e.snapshot_id
              AND (s.branch_code,s.valid_from,s.region_code)=(b.branch_code,b.effective_from,b.region_code)
            WHERE b.branch_key=used.branch_key AND b.branch_code=used.branch_code AND b.source_system=e.source
              AND used.close_date <@ daterange(b.effective_from,b.effective_to,'[)')
              AND used.close_date <@ daterange(s.valid_from,s.valid_to,'[)')
        )
    ))""",
)


def decide_executive(conn, decision_id, as_of, source, fx_source, extract_dates):
    if extract_dates.keys() != EXECUTIVE_FEEDS.keys():
        raise ValueError("Expected balance, loan and FX extract dates.")
    _validate_month_end(extract_dates)
    return _decide_monthly(conn, decision_id, as_of, source, fx_source, extract_dates,
                           EXECUTIVE_PRODUCT, EXECUTIVE_FEEDS, _EXECUTIVE_EVIDENCE)


def decide_branch(conn, decision_id, as_of, source, fx_source, extract_dates):
    if extract_dates.keys() != BRANCH_FEEDS.keys():
        raise ValueError("Expected balance, loan, FX, branch, account and account branch history extract dates.")
    _validate_month_end(extract_dates)
    closing = extract_dates["loan"]
    account = extract_dates["account"]
    branch = extract_dates["branch"]
    if (type(account) is not date or type(branch) is not date or max(account, branch) > closing
            or extract_dates["account_branch_history"] != account):
        raise ValueError("Expected paired account extracts and a branch extract dated by the month-end close.")
    return _decide_monthly(conn, decision_id, as_of, source, fx_source, extract_dates,
                           BRANCH_PRODUCT, BRANCH_FEEDS, _BRANCH_EVIDENCE)


def _validate_month_end(extract_dates):
    closing = extract_dates["loan"]
    if (type(closing) is not date or closing.day != monthrange(closing.year, closing.month)[1]
            or extract_dates["daily_account_balance"] != closing
            or type(extract_dates["fx_rate"]) is not date or extract_dates["fx_rate"] > closing):
        raise ValueError("Expected a shared calendar month-end for balance and loan and FX dated by that close.")


def _decide_monthly(conn, decision_id, as_of, source, fx_source, extract_dates, product, required, query):
    feeds = {f"src_{name}": (fx_source if name == "fx_rate" else source, day)
             for name, day in extract_dates.items()}
    mandatory = {f"src_{name}": codes for name, codes in required.items()}
    return _decide(conn, decision_id, as_of, product, feeds, mandatory, query)


def decide_sector(conn, decision_id, as_of, macro_source, macro_date, sector_source, sector_date):
    feeds = {MACRO: (macro_source, macro_date), SECTOR: (sector_source, sector_date)}
    return _decide(conn, decision_id, as_of, PRODUCT, feeds, dict.fromkeys(feeds, REQUIRED), _SECTOR_EVIDENCE)


def decide_channel(conn, decision_id, as_of, feeds):
    if feeds.keys() != CHANNEL_FEEDS.keys():
        raise ValueError("Expected transaction, channel, transaction type, FX and segment extracts.")
    bank_source = feeds["transaction"][0]
    if any(feeds[name][0] != bank_source for name in feeds if name != "fx_rate"):
        raise ValueError("Transaction, channel, transaction type and segment extracts must share a bank source.")
    return _decide_transaction_product(conn, decision_id, as_of, CHANNEL_PRODUCT, feeds, CHANNEL_FEEDS)


def decide_customer_activity(conn, decision_id, as_of, source, extract_dates):
    if extract_dates.keys() != CUSTOMER_ACTIVITY_FEEDS.keys():
        raise ValueError("Expected transaction, customer, segment, account and transaction type extract dates.")
    feeds = {name: (source, day) for name, day in extract_dates.items()}
    return _decide_transaction_product(conn, decision_id, as_of, CUSTOMER_ACTIVITY_PRODUCT, feeds,
                                       CUSTOMER_ACTIVITY_FEEDS)


def _decide_transaction_product(conn, decision_id, as_of, product, feeds, required):
    expected = {f"src_{name}": value for name, value in feeds.items()}
    mandatory = {f"src_{name}": codes for name, codes in required.items()}
    return _decide(conn, decision_id, as_of, product, expected, mandatory, _TRANSACTION_EVIDENCE)


def decide_portfolio(conn, decision_id, as_of, source, fx_source, extract_dates):
    if extract_dates.keys() != PORTFOLIO_FEEDS.keys():
        raise ValueError("Expected the loan, installment, payment, allocation, segment and FX extract dates.")
    feeds = {f"src_{name}": (fx_source if name == "fx_rate" else source, day)
             for name, day in extract_dates.items()}
    mandatory = {f"src_{name}": codes for name, codes in PORTFOLIO_FEEDS.items()}
    return _decide(conn, decision_id, as_of, PORTFOLIO_PRODUCT, feeds, mandatory, _PORTFOLIO_EVIDENCE)


def _decide(conn, decision_id, as_of, product, feeds, mandatory, evidence_query):
    decision_id = UUID(str(decision_id))
    if type(as_of) is not date or any(
        not isinstance(source, str) or not source.strip() or type(day) is not date or day > as_of
        for source, day in feeds.values()
    ):
        raise ValueError("Expected a named source and an extract date on or before the decision date.")
    request = {dataset: [source, day.isoformat()] for dataset, (source, day) in feeds.items()}
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 30))", (str(decision_id),))
        prior = conn.execute("""
            SELECT data_product_code, as_of_date, request, decision, blocking_rule_codes, warning_rule_codes
            FROM audit.publish_decision WHERE decision_id=%s
        """, (decision_id,)).fetchone()
        if prior:
            if prior[:3] != (product, as_of, request):
                raise ValueError("Decision identity already belongs to a different request.")
            return _result(decision_id, "REPLAYED", *prior[3:])

        sources, dates = zip(*feeds.values())
        rows = conn.execute(evidence_query, (list(feeds), list(sources), list(dates),
                            Jsonb(mandatory), product, int(as_of.strftime("%Y%m%d")))).fetchall()
        blocked, warnings, evidence = set(), set(), {}
        weighted, weights = Decimal(0), 0
        for dataset, run, revision, snapshot, loaded, code, version, status, count, failed, weight, day, discrepancy in rows:
            feed = evidence.setdefault(dataset, dict(run=str(run) if run else None, revision=revision,
                                       snapshot=str(snapshot) if snapshot else None, loaded=loaded, rules={}))
            feed["rules"][code] = [version, status, count, failed, day]
            if discrepancy:
                feed[f"{code.lower().replace('-', '_')}_discrepancy"] = True
                blocked.add(code)
            if not loaded:
                blocked.add("SOURCE_LOAD")
            if status not in ("PASS", "WARN") or not count or (failed and code.startswith(("REC-", "FRE-"))):
                blocked.add(code)
            elif status == "WARN":
                warnings.add(code)
            if count:
                weighted += weight * Decimal(count - failed) / count
                weights += weight
        decision = "BLOCKED" if blocked else "WARN" if warnings else "PASS"
        blocking, warning = sorted(blocked), sorted(warnings - blocked)
        conn.execute("""
            INSERT INTO audit.publish_decision
              (decision_id,data_product_code,as_of_date,request,evidence,decision,blocking_rule_codes,
               warning_rule_codes,reconciliation_status,freshness_status,dq_score)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (decision_id, product, as_of, Jsonb(request), Jsonb(evidence), decision, blocking, warning,
              "BLOCKED" if any(code.startswith("REC-") for code in blocked) else "PASS",
              "BLOCKED" if any(code.startswith("FRE-") for code in blocked) or "SOURCE_LOAD" in blocked else "PASS",
              100 * weighted / weights if weights else None))
        return _result(decision_id, "RECORDED", decision, blocking, warning)


def _result(decision_id, status, decision, blocking, warning):
    return dict(decision_id=str(decision_id), status=status, inserted=int(status == "RECORDED"),
                decision=decision, blocking_rule_codes=blocking, warning_rule_codes=warning)
