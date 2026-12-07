# English Project Pitch — v0.1

## Short summary

I am designing a banking data warehouse and executive BI platform for a fictional Turkish retail bank. The goal is to make deposit, loan quality, customer activity and channel metrics consistent, traceable and safe to publish. Customer-level data is synthetic; official reference series will be added separately. The first week produced a documented model and testable contracts, not a running production system.

## Week 2 implementation update

I built nine synthetic banking sources so I can test a reporting date without exposing customer information. If an account changes branch on Thursday, Wednesday’s extract still shows the old branch with an open-ended assignment. An independent validator checks those boundaries and references. I generated the six-month fixture twice and compared every output byte. The source histories are ready for later warehouse SCD processing.

I extended the fixture with installment schedules, partial payments, write-offs and reversals. I can trace each payment to the installments it settled and reconcile the remaining loan principal in the original currency at the end of June.

## Week 1 interview script

“The business problem behind this project is fragmented banking reporting. If the account, loan and transaction teams calculate a metric independently, management may see different figures for the same reporting date. A dashboard can look convincing while its underlying balances or definitions are wrong.

I started with the decision each metric supports. For example, total deposits are a balance at a point in time, whereas transaction volume is an activity over a period. So balances should not be summed across dates, and ratios like PAR30 should be calculated from the numerator and denominator rather than averaged across branches.

I designed synthetic operational sources for customers, accounts, daily balances, loans, instalments, payment allocations and transactions. The warehouse model has conformed historical dimensions and separate facts for daily balances, transactions, monthly loan snapshots and payment allocations. When a customer changes segment or an account changes branch, I resolve the correct historical dimension version as of the business event. I also keep reversal transactions as separate events so the audit trail remains intact.

Data quality is a release decision, not just a dashboard number. I specified sixty-six rules for completeness, uniqueness, consistency, freshness and financial reconciliation. A critical failure blocks the affected data product even if the average quality score is high. I mapped the ten management KPIs back to source fields and identified the reconciliation control behind each path.

This is currently the end of the design week. I have not claimed measured business savings or a live dashboard. The next implementation step is to generate reproducible synthetic fixtures, ingest them into PostgreSQL, build the transformations and validate the SQL against golden results. Later, I will connect a Power BI executive view to the trusted marts. What I would emphasize in a banking interview is the distinction between a calculation that runs and a figure that can be defended.”

## Practice terms

| Term | Plain-English meaning |
|---|---|
| grain | What one row represents |
| as-of date | The historical date used to choose a valid record |
| reconciliation | Proof that records and money did not disappear or duplicate |
| publish gate | A rule deciding whether a data product can be released |
| restatement | Rebuilding a past result after a late event or correction |
