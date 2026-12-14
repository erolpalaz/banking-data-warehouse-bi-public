# Banking Data Warehouse, Data Quality and Executive BI Platform

An end-to-end data warehouse and BI portfolio project for a fictional Turkish retail bank. The current demo uses synthetic banking, macroeconomic, and sector data.

> **Data disclaimer:** No real bank customer or transaction data is used. All customer-, account-, loan- and transaction-level records are synthetic. Official sources are planned only for macroeconomic and sector references; no official series has been downloaded yet.

## Current status

<!-- status-sync:start -->
**Completed — v1.0 (Maintenance mode)** *(Updated: 2026-12-14 · Latest migration: `047_sector_trusted_observations.sql`, 46 SQL migrations, 10 dbt models, 26 singular dbt tests.)*

Completed 11 dimensions (currency, synthetic date, channel, transaction type, product, branch, customer, account, loan, data-quality rule and indicator definition), 7 fact tables (`fact_fx_rate_daily`, `fact_account_balance_daily`, `fact_transaction`, `fact_loan_snapshot_monthly`, `fact_loan_payment_allocation`, `fact_external_indicator_observation`, `fact_data_quality_result`), 10 dbt KPI views (`KPI-001`–`KPI-010`), staging-to-fact (`REC-002`–`REC-005`) and 10/10 fact-to-mart (`REC-006`) reconciliations. Cross-source publication decisions and trusted-pointer views cover six synthetic marts (sector, channel adoption, customer activity, loan portfolio quality, executive KPI, and the financial portion of branch performance). KPI-010 continues to show the blocking quality result when branch publication is blocked. The Power BI project maps executive publication status to a report table by source pair. Both synthetic REC-007 publication status rows matched across all six fields between SQL and DAX in the open Power BI Desktop model. The user confirmed the Desktop refresh and both report rows. KPI-001 Total Deposits uses the last trusted balance snapshot. The Desktop report and SQL/DAX reconciliation verified a blank on the first block and 125.10 TRY retained on a later block. KPI-002 Gross Loan Balance uses the last trusted month-end loan snapshot. Isolated SQL and the refreshed Desktop model matched all five fields in both synthetic rows. The report showed a blank on the first block and 275.25 TRY on a later block. KPI-003 Loan-to-Deposit Ratio uses both trusted amounts for the same source pair and month-end. The refreshed Desktop model matched isolated SQL for six synthetic scenarios. The report showed 137.63% on a later block, with blanks for the first block, missing amounts, a mismatched month-end and zero deposits. KPI-004 PAR30 divides the outstanding principal of active, non-written-off loans at least 30 days past due by the gross loan balance from the last trusted month-end snapshot. Isolated SQL and the refreshed Desktop DAX engine matched across three synthetic scenarios. The first block remained blank. The trusted October and November 2025 portfolios showed 0% and 25%. KPI-005 NPL divides the outstanding principal of active, non-written-off loans at least 90 days past due by gross loan balance from the same trusted month-end portfolio. Isolated SQL and refreshed Desktop DAX matched for three synthetic scenarios: blank on the first block, 0% for the trusted October portfolio and 25% for the trusted November portfolio. KPI-006 Active Customers counts distinct customers with eligible, unreversed transactions in the inclusive 30-day window, using history through the trusted transaction load for each bank source. Isolated SQL and refreshed Power BI Desktop matched three synthetic rows: blank on the first block, one customer retained on a later block, and zero when the trusted window had no eligible customers. KPI-007 Digital Transaction Ratio divides eligible digital transactions by all eligible transactions from the start of the trusted publication month through its as-of date. Transactions reversed by that date are excluded. The clean reproduction matched five synthetic rows and 45 fields between isolated SQL and refreshed Desktop DAX. The DAX result returned a blank on the first block, 50% from the retained publication, 0% with only non-digital activity and a blank with a zero denominator.
KPI-008 Monthly Balance Growth compares trusted balances for consecutive calendar month-ends in separate deposit and loan series for the same bank and FX source pair. Isolated SQL and refreshed Power BI Desktop matched all 91 fields across seven synthetic rows. A later block retained 50% deposit growth and 25% loan growth. A missing or zero prior balance leaves the growth rate blank.
KPI-009 Transaction Count and Amount shows the count and gross TRY amount of eligible, unreversed transactions from the start of the trusted publication month through its as-of date in the Channel Adoption report. Isolated SQL and refreshed Power BI Desktop matched across five synthetic rows and 40 fields. Both measures are blank on a first block, retain the previous trusted values on a later block, and show zero when a trusted publication has no eligible transactions.
KPI-010 Data Quality Score shows the weighted dbt score, rule outcome and any blocking rule codes by pipeline run and dataset on a dedicated synthetic Data Quality page. Isolated SQL and refreshed Power BI Desktop matched across five synthetic runs and 50 fields. Both BLOCKED and WARN occurred at 99.30%. The score and outcome were blank for an unevaluated run. The first KPI-010 integration run passed 160 of 161 tests. The corrected test passed on its focused rerun. The KPI-010 close cited the fully passing integration run from KPI-009.
The synthetic Branch Performance page shows branch-level deposits and gross loan balances from the last trusted financial month-end, the latest decision date, and the freshness warning for each source pair. Isolated SQL and refreshed Power BI Desktop matched across three synthetic rows and 33 fields. Financial values were blank on the first block. A later block retained the November 30, 2025 values. Totals across FX sources remained blank. A financial data warning distinguishes a mismatch in the trusted inputs from a branch with no balance for a measure. All 161 isolated integration tests passed across the initial run and two focused reruns. dbt passed 87/87.
The synthetic Loan Portfolio Quality page shows the latest decision and the trusted portfolio month-end separately for each bank and FX pair. Gross loan balance, PAR30 and NPL use the trusted loan load. A blocked latest decision triggers a freshness warning. Isolated SQL and refreshed Power BI Desktop matched across three synthetic rows and 42 fields. The first block left the measures blank. A later block retained the November close and its 25% NPL ratio.
The synthetic Sector Benchmark page shows the latest decision, freshness warning and the observation revisions pinned to the last PASS/WARN decision for each macro and sector source pair. Isolated SQL and refreshed Power BI Desktop matched across three synthetic rows and 51 fields. The later block retained the macro value of 5.25 and the sector value of 3.75. The blocked sector revision was excluded.
The public snapshot at 224e6f8 was reproduced on Windows in a fresh clone with new Python 3.12 environments and an empty postgres-test volume. All 161 integration tests, 87 dbt data tests, and 14 REC-007 fixture commands passed. Refreshed Desktop DAX matched isolated SQL across 52 rows, 486 fields, and 16 aggregate checks. Four synthetic report screenshots were captured.
In the KPI-003 verification, isolated SQL and refreshed Desktop DAX matched across six synthetic rows and 54 fields. The filtered report showed 137.63% from the trusted 30 November close after the 31 December 2025 block and a blank ratio on the first block. The first refresh in each of two fresh Desktop copies hit a cyclic reference error. Retrying the refresh in each copy succeeded. The full integration suite and 181-day rehearsal were not rerun in this stage.
A follow-up changed the Channel Adoption import to query the same PostgreSQL view directly. Both fresh Desktop copies passed their first refresh. KPI-003 and KPI-007 matched isolated SQL. The internal cause of the cyclic reference remains unconfirmed.

- **Last recorded verification (2026-12-08, `047_sector_trusted_observations.sql`):** Against isolated `postgres-test` on port `55432`, the full integration suite passed **161/161** (`0` skipped) and dbt built **10 views** with **87/87 data tests** passing.
- **Quick verification.** Run `python scripts/verify_dw_gate.py --quick` (runs Week 1 contract checks, offline unit tests including status-doc drift checks, and isolated PostgreSQL integration tests when `postgres-test:55432` is reachable).
- **Full rehearsal.** Run `python scripts/verify_dw_gate.py --full-rehearsal`. On 8 December 2026, the 181-day WF-1 rehearsal passed on an empty test volume. The first load accepted 1,815 snapshots and 368,369 raw rows across 15 synthetic datasets, with zero quarantined rows. Replay produced zero new raw or dimension rows. Seven as-of queries found zero missing or ambiguous matches.
- **Next step:** Project v1.0 is complete (maintenance mode). To reproduce the synthetic report locally, follow the setup guide and the KPI-003 case study below.
<!-- status-sync:end -->

## Case study: a blocked month-end in Power BI

Can a manager still see a trustworthy loan-to-deposit ratio when the latest month-end is blocked? This REC-007 example uses a fictional bank and TRY-only amounts.

1. **Source to warehouse.** Synthetic loan records and daily account balances land as raw snapshot revisions, pass staging validation, and feed `fact_loan_snapshot_monthly` and `fact_account_balance_daily`. [Fixture](scripts/prepare_executive_kpi003.py)
2. **Publication decision.** The executive gate checks the balance, loan and FX inputs for the close. For each bank and FX source pair, the pointer exposes the latest decision and the snapshot IDs from the last `PASS` or `WARN`. The REC-007 fixture inserts decision records directly to test how SQL and Power BI use them. [Gate](src/banking_dw/publication.py) · [Pointer](sql/migrations/035_executive_publication_pointer.sql)
3. **Power BI result.** The `audit.executive_trusted_kpis` view calculates the balances from the pinned snapshots, and Power BI imports that view and calculates the ratio with DAX `DIVIDE`. For `SYN-KPI003-FX-PRIOR`, the latest decision is `BLOCKED` on 31 December 2025. The freshness warning is on, and the trusted 30 November balances yield **137.63%** as displayed (275.25 TRY in gross loans ÷ 200.00 TRY in deposits). `SYN-KPI003-FX-FIRST` has no trusted month-end, so its ratio is blank. [Trusted SQL view](sql/migrations/043_executive_trusted_balance_growth.sql) · [DAX comparison](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-003.dax)

To reproduce the six cases, follow the KPI-003 instructions below and filter to bank source `SYN-REC007-KPI003-RATIO`. [Türkçe vaka anlatımı](docs/overview/project_narrative_tr.md)

## Power BI setup and examples

### Open the synthetic executive publication report

The [Turkish local setup guide](docs/setup_local_tr.md) covers the Python environment and the local `.env` file. For Power BI, use Windows and Power BI Desktop. The project imports from the isolated test service at `localhost:55432`, database `banking_dw_test`. When Desktop asks for PostgreSQL credentials, use the `banking_test` user and the test password you configured locally.

If refresh reports that a password was not provided, open **Transform data → Data source settings**,
edit permissions for `localhost:55432;banking_dw_test`, and enter the test credentials under **Database**.

Each row represents one bank and FX source pair. **Son karar** is the latest decision at refresh time. After a blocked decision, **Güncellik uyarısı** is true and **Güvenilir tarih** shows the last trusted date. This date is blank when the pair has never had a trusted publication.

From the repository root, create the separate dbt environment with Python 3.12.
The pinned dbt dependencies fail to start under Python 3.14.

```powershell
py -3.12 -m venv dbt/.venv
.\dbt\.venv\Scripts\python.exe -m pip install -r dbt/requirements.txt
 ```

With the project Python environment active, start the isolated test service, prepare the status fixture and build the dbt views.

```powershell
docker compose --profile test up -d --wait postgres-test
python scripts/prepare_executive_rec007.py
python scripts/build_dbt.py --test-db
```

The fixture applies the current migrations and leaves three immutable synthetic decisions in the test database. Rerunning it uses the same decision IDs and reports `inserted=0`. Open [Executive.pbip](powerbi/Executive.pbip), select **Refresh**, and filter **Banka kaynağı** to `SYN-REC007-BANK`. Both rows should show `BLOCKED`, a decision date of `2099-02-28`, and a true freshness warning. The trusted date should be blank for `SYN-REC007-FX-FIRST` and `2099-01-31` for `SYN-REC007-FX-PRIOR`.

In Desktop's DAX Query View, run [REC-007.dax](powerbi/Executive.SemanticModel/DAXQueries/REC-007.dax). Compare all six fields in both rows with the fixture script's SQL output and check that the report table shows the same values. Compare dates by calendar date, treat SQL NULL and DAX BLANK as the same empty value, and compare the warning as a Boolean.

For KPI-001 Total Deposits, run `python scripts/prepare_executive_kpi001.py` against the same isolated service. Refresh Desktop and run [REC-007-KPI-001.dax](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-001.dax). Compare the returned amounts in TRY to the fixture's SQL output at two decimal places. The first blocked pair remains visible with a blank amount. The later blocked pair retains 125.10 TRY from the trusted September 2025 snapshot. The second DAX result verifies a blank total when both source pairs are selected.

For KPI-002 Gross Loan Balance, run `python scripts/prepare_executive_kpi002.py`, refresh Desktop, and run the [KPI-002 DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-002.dax). Compare the two rows to SQL by source pair. The first blocked pair has a blank amount. The later blocked pair retains 275.25 TRY from the trusted November 2025 snapshot. The second result verifies two source pairs and a blank total across them.

For KPI-003 Loan-to-Deposit Ratio, run `python scripts/prepare_executive_kpi003.py`, refresh Desktop, and run the [KPI-003 DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-003.dax). Compare all seven fields for each of the six source pairs, using an absolute tolerance of `1e-8` for the unformatted ratio. Filter the report to `SYN-REC007-KPI003-RATIO`. The later blocked pair with both trusted November 2025 balances shows 137.63%. The first block, a mismatched month-end, missing amounts, and zero deposits each show a blank ratio. The second DAX result checks that all six distinct pairs are present and the ratio is blank across them.

For KPI-004 PAR30, run `python scripts/prepare_executive_kpi004.py`, refresh Desktop, and run the [KPI-004 DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-004.dax). Compare all seven fields for the three source pairs against SQL. Filter the report to `SYN-REC007-KPI004-PAR30`. The first block shows a blank ratio, the trusted October portfolio shows 0.00%, and the trusted November portfolio shows 25.00%. The 30-day loan contributes its full 100.00 TRY outstanding balance out of 400.00 TRY gross, while the 29-day loan contributes zero to the numerator. The second DAX result checks that the balance and ratio are blank across multiple pairs.

For KPI-005 through KPI-009, run the matching fixture from the repository root, refresh Desktop, and compare the linked DAX query with the fixture's SQL output.

| KPI | Fixture command | DAX query |
| --- | --- | --- |
| KPI-005 NPL | `python scripts/prepare_executive_kpi005.py` | [KPI-005](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-005.dax) |
| KPI-006 Active Customers | `python scripts/prepare_executive_kpi006.py` | [KPI-006](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-006.dax) |
| KPI-007 Digital Transaction Ratio | `python scripts/prepare_executive_kpi007.py` | [KPI-007](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-007.dax) |
| KPI-008 Monthly Balance Growth | `python scripts/prepare_executive_kpi008.py` | [KPI-008](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-008.dax) |
| KPI-009 Transaction Count and Amount | `python scripts/prepare_executive_kpi007.py --include-amount` | [KPI-009](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-009.dax) |

For KPI-010 Data Quality Score, build the dbt test views as shown above, run `python scripts/prepare_executive_kpi010.py`, and refresh Desktop. On **Sentetik veri kalitesi**, each row shows the score and rule outcome for one pipeline run and dataset. The page includes blocked runs and their blocking rule codes. Run the [KPI-010 DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-KPI-010.dax) and compare its five rows to the fixture's JSON output. Compare scores on the 0–100 scale with an absolute tolerance of `1e-6` percentage points. Compare the ordered rule codes as comma-separated text and treat SQL NULL and DAX BLANK as equivalent. Both multi-run results should have blank scores.

For Branch Performance, run `python scripts/prepare_branch_performance.py` and refresh Desktop. On **Sentetik şube performansı**, filter to `SYN-REC007-BRANCH` and run the [Branch Performance DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-Branch.dax). Compare all eleven fields in the three rows to the fixture's JSON output. The first blocked pair shows a freshness warning and blank financial values. The later block retains the November 2025 close. Branch SYN-B01 has 125.10 TRY in deposits and 275.25 TRY in gross loans. SYN-B02 has 88.40 TRY in deposits and a blank loan balance. Both measures are blank across the two source pairs. A separate financial data warning identifies a mismatch in the trusted publication's financial inputs.

For Loan Portfolio Quality, run `python scripts/prepare_portfolio_quality.py` and refresh Desktop. Open **Sentetik kredi portföyü kalitesi**, filter to `SYN-REC007-KPI005-NPL`, and run the [Portfolio Quality DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-Portfolio.dax). Compare the three rows and fourteen fields to the fixture's SQL output. The first blocked pair has blank portfolio values. The later block retains the November 2025 close with a 400.00 TRY gross balance, 100.00% PAR30 and 25.00% NPL. The October PASS pair shows 0.00% NPL. All five measures are blank across the three pairs. The report separates decision dates from the portfolio month-end and shows a separate portfolio data warning when trusted loan inputs fail validation.

For Sector Benchmark, run `python scripts/prepare_sector_benchmark.py` and refresh Desktop. Open **Sentetik sektör karşılaştırması**, filter the macro source to `SYN-REC007-SECTOR-MACRO`, and run the [Sector Benchmark DAX query](powerbi/Executive.SemanticModel/DAXQueries/REC-007-Sector.dax). Compare all seventeen fields across three rows to the fixture's SQL output. The first blocked pair shows blank observations. The later block retains the trusted September observations, 5.25 PERCENT for macro and 3.75 PERCENT for sector. The blocked 9.75 revision stays outside the report. Values use their source units and stay blank when multiple observations share a total.

### Synthetic Power BI examples

From a fresh Windows clone of the public snapshot, the refreshed Desktop model matched
the isolated SQL fixtures across 52 rows and 486 fields in the 14 REC-007 DAX
files. The screenshots show selected portions of the synthetic report tables.

![Synthetic branch performance showing retained balances and blocked decisions](docs/overview/powerbi/branch-performance.png)

- [Loan portfolio quality](docs/overview/powerbi/loan-portfolio-quality.png)
- [Sector benchmark](docs/overview/powerbi/sector-benchmark.png)
- [Data quality](docs/overview/powerbi/data-quality.png)

## Generate and validate Day 2 sources

From the project root with the project virtual environment active, choose a new output directory.

```powershell
python -m banking_dw.cli generate-day02 --output data/generated/my-day02
python -m banking_dw.cli validate-day02 --input data/generated/my-day02
```

Both commands run offline. They read `metadata/synthetic_scenarios.yml` by default and accept an alternative scenario YAML via `--config`. Use the same configuration for both commands. The generator reserves a new directory, writes one JSONL file per source and extract date, and publishes `manifest.json` last. Each entry records the row count, byte count and SHA-256. Generated files stay outside Git.

The four daily extracts capture customers, accounts, segment history and servicing-branch history as known at the close of each day. Five reference catalogues apply from the first day. Across both runs, each fixture contained 729 JSONL files, 343,517 rows and 43,578,947 JSONL bytes. These source histories provide inputs for a future warehouse SCD Type 2 transformation.

## Generate and reconcile Day 3 sources

Run these commands after generating the Day 2 directory above. Both validate the parent fixture and use its customers, account lifetimes, branches, currencies and channels.

```powershell
python -m banking_dw.cli generate-day03 --day02 data/generated/my-day02 --output data/generated/my-day03
python -m banking_dw.cli validate-day03 --day02 data/generated/my-day02 --input data/generated/my-day03
```

Day 3 writes daily loan snapshots, contractual installment plans at origination, and daily payment, allocation, status and transaction events. Its first extract date includes complete product and transaction-type catalogues with a personal loan and a system fee. When combining the fixtures, use the Day 3 versions of those two catalogues. The manifest records the parent manifest’s SHA-256.

The six-month fixture contains 400 loans and 12,000 transactions. All 138 payments reconcile to 150 allocations in their original currencies. Two runs produced identical bytes in all 1,089 files, including the manifest. FX conversion and portfolio KPIs remain future work.

## Stage one raw revision

After applying migration `003_typed_staging.sql` to the intended database, use the snapshot UUID returned by `ingest`:

```powershell
python -m banking_dw.cli stage --snapshot-id <snapshot-uuid>
```

The command reads the immutable raw revision, classifies every row and returns the raw, accepted and quarantined counts. Accepted records retain their raw keys in the corresponding typed table (for example, `stg.account`). Inspect `audit.quarantine_inventory` for rejected records and rule codes, and `audit.staging_run` for completed reconciliations. Repeating the command checks the persisted counts and returns `REPLAYED`. A completed staging run can include quarantined records.

## Rehearse the six-month synthetic load

With the project virtual environment active and the Compose `postgres-test` service healthy, run the command from the project root. Choose a new directory for each invocation.

```powershell
python -m banking_dw.cli rehearse-week02 --output data/generated/rehearsal-1
python -m banking_dw.cli rehearse-week02 --output data/generated/rehearsal-2
```

The command verifies the PostgreSQL cluster identifier against the test container, checks the database and role, generates and validates both sets of extracts, and applies pending test migrations. For each selected file it verifies the manifest checksum, ingests revision 1 and checks that every raw row reached exactly one staging destination. An empty extract also gets a snapshot and an audit record.

Each output directory contains the two synthetic fixtures, an `attempts.jsonl` journal linking completed files to database audit records, and a `report.json` published after reconciliation. On interruption, rerun with the same settings and a new directory. Identical inputs reuse existing raw and staging snapshots. The report counts newly inserted rows separately from rows verified on replay. Generated files and reports stay under the Git-ignored `data/generated/` directory.

## WF-1 rehearsal and replay gate

With the project virtual environment active and `postgres-test` running, select a mode from the project root.

```powershell
python scripts/verify_dw_gate.py --quick
python scripts/verify_dw_gate.py --full-rehearsal --max-days 3
python scripts/verify_dw_gate.py --full-rehearsal
```

Quick mode verifies the Compose cluster, database and role on localhost port 55432, checks the Week 1 contracts, and runs the offline and integration suites. The offline suite reports database tests as skipped. Integration mode requires every test to run.

Full mode runs the synthetic Week 2 rehearsal twice, loads all nine dimension loaders from the audited snapshot journal or the quality catalogue, and runs every `sql/examples/*_as_of.sql` query. The date dimension is seeded by migration. Replay requires the same raw snapshot IDs, zero new raw and dimension rows, and replayed staging runs. Each invocation writes a new `data/generated/gate-<UTC timestamp>/report.json` with per-pass counts, per-query coverage and the final gate status. A failed check returns a nonzero exit code.

`--max-days` shortens the scenario calendar before generation and retains the configured entity and transaction counts. Omitting it uses the full 181 days. The short scenario has its own deterministic source identity.

## Load the shared currency dimension

After migration `004_currency_dimension.sql` and a completed staging run, use the snapshot ID for `src_currency`. For the synthetic rehearsal above, PowerShell can read the ID from its journal.

```powershell
$currency = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json | Where-Object { $_.staging.dataset -eq 'src_currency' }
python -m banking_dw.cli load-currency --test-db --snapshot-id $currency.snapshot_id
```

`--test-db` verifies the Compose test cluster, database and role before loading. Omitting the flag selects the configured application database. The load matches staged ISO codes to reference attributes in `metadata/dimensional_model.yml`. Each ISO currency gets one permanent key shared across sources. TRY is the reporting currency. Keys 0 and −1 represent unknown and inapplicable members.

The command returns the number of matched and inserted members. A replay checks the stored attributes and retains the first-load lineage. A conflicting Type 0 attribute or any quarantined row rejects the entire batch. `audit.currency_dimension_load` links each successful catalogue revision to its staged snapshot.

## Use the reporting calendar

Migration `008_synthetic_date_dimension.sql` installs the Type 0 **synthetic training calendar** in `dw.dim_date`. The 2025 calendar includes 31 December 2024 so the first reporting day can resolve its preceding session. Join on `full_date` to obtain a stable YYYYMMDD key. Use `iso_week_year` with `week_of_year` for weekly reports. Keys 0 and −1 represent unknown and inapplicable dates.

The project defines its own training sessions. Weekends and the second Wednesday of each month are closed. The fourth Friday is a half day. All other weekdays are full days. Both full and half days count toward `previous_business_date_key`, which refers to the strictly preceding open date. All dated rows carry `SYNTHETIC_CALENDAR_V1`. FX valuation requires a separate rate source and publication date.

Fresh installs start the calendar at migration 008. Databases that previously applied 005 retain that audit entry and receive the same synthetic sessions while preserving their date keys. Older local Git commits contain the retired calendar. Use a history-free snapshot of the reviewed files for any future public release.

## Load channel history

After applying migration `006_channel_dimension.sql`, load the staged channel catalogue from the synthetic rehearsal. The migration enables PostgreSQL's bundled `btree_gist` extension to prevent overlapping versions of a channel within one source system.

```powershell
$channel = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json | Where-Object { $_.staging.dataset -eq 'src_channel' }
python -m banking_dw.cli load-channel --test-db --snapshot-id $channel.snapshot_id
```

Each full extract contains the source's channel history. The loader preserves existing keys, closes open periods and inserts new versions in one transaction. It rejects quarantined input, omitted history and changes to previously stored classifications. Previously loaded snapshots can be replayed. New snapshots must progress in extract-date and revision order.

Join each event by source system, channel code and Istanbul business date. A version includes its start date and excludes its end date. The portfolio rehearsal matched all 12,000 synthetic events to one version each. The coverage query includes failed and reversed events. [SQL example](sql/examples/channel_as_of.sql)

## Load transaction type history

Migration `007_transaction_type_dimension.sql` creates `dw.dim_transaction_type`. Use the complete Day 3 catalogue selected by the synthetic Week 2 rehearsal. With the test database migrated, load the staged snapshot from its journal.

```powershell
$typeRow = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json | Where-Object { $_.staging.dataset -eq 'src_transaction_type' }
python -m banking_dw.cli load-transaction-type --test-db --snapshot-id $typeRow.snapshot_id
```

Each version records whether the type is financial and whether it qualifies for the active-customer calculation. For example, a system fee is financial and has its eligibility flag cleared. The event itself supplies the initiator, transaction status and reversal linkage required by MAP-010. In the six-month rehearsal all 12,000 events resolved to one type version at their Istanbul business date. [Coverage query](sql/examples/transaction_type_as_of.sql)

## Resolve account and loan snapshots to products

Migration `009_product_dimension.sql` creates the product dimension and its load ledger. The rehearsal uses the complete Day 3 product catalogue, which includes deposits and personal loans.

```powershell
$product = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json | Where-Object { $_.staging.dataset -eq 'src_product' }
python -m banking_dw.cli load-product --test-db --snapshot-id $product.snapshot_id
```

Join by source system and product code at the daily snapshot date. A product version includes its start date and excludes its end date. The source supplies the family and validity period. Dated synthetic group and category changes take effect when a catalogue extract reaches the change date. A spelling correction in a new load updates the product name across its versions and preserves their keys. Product status is unknown in the source and remains null.

The six-month synthetic rehearsal matched 68,751 account rows and 10,428 loan rows to exactly one product each. The coverage query also checks that each matched product belongs to the expected family. [SQL example](sql/examples/product_as_of.sql)

## Resolve servicing branches on the snapshot date

Migration `010_branch_dimension.sql` adds the branch history and its load ledger. After staging the synthetic branch catalogue, use its snapshot ID.

```powershell
$branch = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json | Where-Object { $_.staging.dataset -eq 'src_branch' }
python -m banking_dw.cli load-branch --test-db --snapshot-id $branch.snapshot_id
```

A region transfer creates a branch version from its effective date. Earlier snapshots retain the previous region. Branch names are synthetic labels. Correcting a label on a new load preserves the historical keys. City, operating status and opening and closing dates remain null because the source does not supply them.

For an account, select its servicing assignment from the history extract for the same day, then resolve the branch version. A loan snapshot carries its branch code directly. Both joins use the source system and a validity interval that excludes the end date. In the synthetic rehearsal, 63,814 active account rows and 10,428 loan rows each matched one branch. The 4,937 closed account rows had no current assignment. [Coverage query](sql/examples/branch_as_of.sql)

## Load daily customer history

Migration `011_customer_dimension.sql` creates `dw.dim_customer` and a ledger linking each load to its customer and segment extracts. After staging the rehearsal, load the daily pairs in date order. For example, the first pair can be read from the journal.

```powershell
$journal = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json
$day = '2025-01-01'
$customer = $journal | Where-Object file -eq "$day/src_customer.jsonl"
$segment = $journal | Where-Object file -eq "$day/src_customer_segment_history.jsonl"
python -m banking_dw.cli load-customer --test-db --snapshot-id $customer.snapshot_id --segment-snapshot-id $segment.snapshot_id
```

The first load starts coverage on the observation date. Each subsequent pair must cover the next calendar day for the same source. Segment, status and city changes create a version valid from that day. The loader checks the full segment timeline from acquisition, rejects rewritten history, and accepts an exact replay of any published pair. Replacing a published extract with a different revision requires a separate correction process.

In the 181-day synthetic rehearsal, 1,000 customers produced 1,199 versions. All 93,738 daily customer rows and every customer reference on the 68,751 account rows and 10,428 loan rows matched one version on the snapshot date. [Coverage query](sql/examples/customer_as_of.sql)

## Load daily account history

Migration `012_account_dimension.sql` creates the account dimension and its daily load ledger. Load the account and servicing-branch extracts together in observation-date order. Each pair must come from the same source and date.

```powershell
$journal = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json
$day = '2025-01-01'
$account = $journal | Where-Object file -eq "$day/src_account.jsonl"
$history = $journal | Where-Object file -eq "$day/src_account_branch_history.jsonl"
python -m banking_dw.cli load-account --test-db --snapshot-id $account.snapshot_id --branch-snapshot-id $history.snapshot_id
```

Each account retains its opening date and contract currency. A change in owner, product, servicing branch or status starts a new version on the observation date. A closed account remains observable with its closing date and no servicing branch. A correction to the technical-account flag updates all versions in place. The first observation establishes the start of warehouse coverage. Later loads must be consecutive and preserve previously published branch assignments.

All 68,751 synthetic account snapshots and 12,000 synthetic transactions matched exactly one account version. The transaction check uses the event's Istanbul date and includes system fees, failures and reversals. [Coverage query](sql/examples/account_as_of.sql)

## Load daily loan contract history

Migration `013_loan_dimension.sql` creates the loan dimension and its daily load ledger. Start with the origination history for the portfolio and load consecutive daily pairs, including days with an empty event extract.

```powershell
$journal = Get-Content data/generated/rehearsal-1/attempts.jsonl | ConvertFrom-Json
$day = '2025-01-01'
$loans = $journal | Where-Object file -eq "$day/src_loan.jsonl"
$events = $journal | Where-Object file -eq "$day/src_loan_status_event.jsonl"
python -m banking_dw.cli load-loan --test-db --snapshot-id $loans.snapshot_id --event-snapshot-id $events.snapshot_id
```

Each new loan needs its disbursement event. The loader checks that the day's ordered events lead to the status reported in the loan snapshot. Two events on the same loan with an identical timestamp require review because the source supplies no sequence number. A change in product, servicing branch, maturity or cumulative restructuring count opens one new end-of-day contract version. Closing or writing off a loan preserves its contract history. Balances and delinquency belong to the planned monthly loan fact.

Contractual interest rates are unavailable in the source. Original term in months is derived once when the first maturity matches a whole calendar-month offset from disbursement, including month-end clipping. Irregular terms remain null. In the rehearsal, all 10,428 daily loan observations matched their source terms. Installments, payments, allocations and events also resolved to a single contract version. [Coverage query](sql/examples/loan_as_of.sql)

## Business problem

Management reports need an auditable distinction between a contractual due date and an actual payment. Day 3 supplies both histories so a report can reconstruct what was outstanding on a given day.

Management reports are frequently produced from fragmented operational systems with inconsistent KPI definitions, manual reconciliation and limited traceability. This project creates a governed analytical data platform that provides a single source of truth for deposit growth, loan portfolio quality, customer activity, channel adoption and data quality.

## Target users

- Executive management
- Retail banking and product teams
- Credit risk and portfolio management
- Branch and channel managers
- BI and data analysts
- Data quality and data governance teams

## Planned architecture

```mermaid
flowchart TD
    S["Synthetic operational data and official references"] --> I["Python and Airflow ingestion"]
    I --> R["PostgreSQL raw and staging"]
    R --> W["dbt warehouse and data marts"]
    W --> B["Power BI executive platform"]
    Q["Data quality, metadata and lineage"] -.-> I
    Q -.-> W
```

## Planned analytical domains

- Customers and segments
- Deposit accounts and daily balances
- Loans, instalments and payments
- Financial transactions and channels
- Products, branches and currencies
- Macroeconomic and banking-sector benchmarks
- Data quality monitoring

## Initial management KPIs

1. Total deposits
2. Gross loan balance
3. Loan-to-deposit ratio
4. Portfolio at Risk 30+
5. Non-performing loan ratio
6. Active customers
7. Digital transaction share
8. Monthly balance growth
9. Transaction count and amount
10. Data quality score

## Technology roadmap

PostgreSQL, SQL, Python, pandas, SQLAlchemy, dbt Core, Power BI, Docker Compose, pytest, Pandera, GitHub Actions and Apache Airflow.

The MVP is intentionally built before orchestration and advanced tooling are introduced.

## Repository structure

```text
docs/                 Business, architecture and methodology documents
src/                  Reusable Python modules
sql/                  DDL, reconciliation and analytical SQL
dbt/                  Transformation models and tests
tests/                Automated Python and integration tests
powerbi/              Dashboard documentation and deliverables
orchestration/         Scheduled workflow definitions
data/sample/           Small, non-sensitive sample data only
```

## Delivery principles

- Define the business decision before writing code.
- Use clear and testable KPI definitions.
- Preserve source-to-report traceability.
- Separate application-time information from future outcomes.
- Do not report invented business impact as a real result.
- Keep secrets and machine-specific settings outside source code.
- Document assumptions, limitations and rejected alternatives.

## Documentation

- [Turkish project summary](docs/overview/project_summary_tr.md)
- [Project charter](docs/project_management/project_charter_tr.md)
- [Business requirements](docs/brd/business_requirements_tr.md)
- [KPI catalogue](docs/data_dictionary/kpi_catalog_tr.md)
- [Scope and assumptions](docs/methodology/scope_and_assumptions_tr.md)
- [Source-system inventory](docs/architecture/source_system_inventory_tr.md)
- [Conceptual data model](docs/architecture/conceptual_data_model.md)
- [Week 1 / Day 2 completion report](docs/project_management/week_01_day_02_completion.md)
- [Dimensional model](docs/architecture/dimensional_model_tr.md)
- [Key and SCD strategy](docs/architecture/key_and_scd_strategy_tr.md)
- [Data warehouse bus matrix](docs/architecture/data_warehouse_bus_matrix.md)
- [Star schemas](docs/architecture/star_schemas.md)
- [Dimensional data dictionary](docs/data_dictionary/dimensional_data_dictionary_tr.md)
- [KPI lineage matrix](docs/data_dictionary/kpi_lineage_matrix_tr.md)
- [Machine-readable model contract](metadata/dimensional_model.yml)
- [Week 1 / Day 3 completion report](docs/project_management/week_01_day_03_completion.md)
- [Data-quality framework](docs/data_quality/data_quality_framework_tr.md)
- [Data-quality rule catalogue](docs/data_quality/data_quality_rule_catalog_tr.md)
- [Reconciliation framework](docs/data_quality/reconciliation_framework_tr.md)
- [Quarantine and publish gate](docs/data_quality/quarantine_publish_gate_tr.md)
- [Data-quality test scenarios](docs/testing/day_04_data_quality_test_scenarios_tr.md)
- [Machine-readable DQ contract](metadata/data_quality_rules.yml)
- [Week 1 / Day 4 completion report](docs/project_management/week_01_day_04_completion.md)
- [Source-to-target mapping](docs/architecture/source_to_target_mapping_tr.md)
- [Source contracts](metadata/source_contracts.yml)
- [KPI mapping contract](metadata/source_to_target.yml)
- [Synthetic scenario contract](metadata/synthetic_scenarios.yml)
- [Synthetic scenario method](docs/methodology/synthetic_data_scenarios_tr.md)
- [Week 1 architecture review](docs/project_management/week_01_review_tr.md)
- [Week 1 / Day 5 completion report](docs/project_management/week_01_day_05_completion.md)
- [Turkish project narrative](docs/overview/project_narrative_tr.md)
- [English interview pitch](docs/overview/project_pitch_en.md)
- [Physical foundation and as-of source history](docs/architecture/physical_foundation_tr.md)
- [Windows/Linux setup and test guide](docs/setup_local_tr.md)
- [Week 2 / Day 1 verification record](docs/project_management/week_02_day_01_status.md)
- [Week 2 backlog](docs/project_management/week_02_backlog.md)

## Reproducibility

Non-database checks can be reproduced with Python 3.11+:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python scripts/validate_week01_contracts.py
.venv/bin/python scripts/run_tests.py
```

This validates references, input handling, configuration and PostgreSQL outer SQL
syntax, **not** a live ETL run. Database tests are explicitly skipped without opt-in.
See the setup guide for Docker, migrations, sample ingestion and
`scripts/run_tests.py --integration`. Typed staging covers the 19 source contracts.
The warehouse includes the currency, date, channel, transaction type, product, branch,
customer, account, loan, quality-rule and indicator dimensions. Fact loaders cover
daily FX rates and account balances, transactions, monthly loan snapshots, loan payment
allocations, external indicator observations and quality results.

After migration 014, run `python -m banking_dw.cli load-dq-rules --test-db` to load
`metadata/data_quality_rules.yml` into the verified test database. Each rule starts
at version 1. Increment its per-rule `rule_version` when changing its definition,
including a referenced severity policy or threshold. Old versions remain queryable
by rule code and version. A NULL `is_blocking` denotes a threshold-dependent decision.

After migrations 024–025, publish the counts produced by an evaluator for one
completed original pipeline run. Use the logical quality run date from the
date dimension. The pipeline run supplies the dataset.

```bash
python -m banking_dw.cli load-data-quality-results --pipeline-run-id UUID --run-date 2025-02-01 --results results.json --test-db
```

Example JSON with counts from a synthetic customer check:

```json
[
  {"rule_code": "CUS-002", "rule_version": 1, "records_evaluated": 3, "records_failed": 2},
  {"rule_code": "CUS-003", "rule_version": 1, "records_evaluated": 3, "records_failed": 0}
]
```

The loader publishes one immutable result per rule, dataset and pipeline run.
Submit the exact rule version used by the evaluator. For a failed,
threshold-dependent rule whose threshold needs evidence beyond row counts,
include a boolean `threshold_exceeded` from the evaluator. Zero evaluated
rows yield `NOT_EVALUATED` and a NULL pass rate. A replay adds zero rows.
When a failed rule already appears in staging quarantine for the run, the
result links to that snapshot in `audit.quarantine_inventory`. Reported
failures must cover the matching quarantine records. Links reflect the
evidence available at first publication. Evaluators may publish additional
rules for the same logical run date in later batches. The caller supplies
checks and counts, including successful checks.

After migration 030, record a publication decision for the synthetic sector
context product. Supply the expected extract date for each source. For example:

```shell
python -m banking_dw.cli decide-sector-publication --test-db --decision-id 46de041b-a836-4d45-81ff-9b67e3175b6a --as-of 2025-05-02 --macro-source SYN-MACRO --macro-date 2025-05-01 --sector-source SYN-SECTOR --sector-date 2025-05-02
```

The command records both feeds' evidence in `audit.publish_decision`. It exits
with 0 for PASS or WARN, 2 for BLOCKED, and 1 for an operational error.
Replay the same request and UUID to retrieve the recorded outcome. Use a new
UUID to evaluate the evidence currently available for that business date.

After migration 031, query `audit.sector_publication_pointer` for the macro
and sector source pair. The view returns the latest gate outcome alongside
the last PASS or WARN decision's two exact snapshot IDs. A BLOCKED outcome
sets `freshness_warning` and retains the trusted pair. Before the first
successful publication, both snapshot IDs are NULL. A source pair with no
decision has no row. Business date takes precedence over decision time,
so a later backfill for an older business date cannot replace a newer release.
The rule-code arrays describe the latest decision. Use `trusted_decision_id`
to look up the rules and evidence for the snapshots being served.

Use `decide-channel-publication` to record a gate decision for the synthetic
channel adoption product. Supply the scheduled extract for each dependency:

```shell
python -m banking_dw.cli decide-channel-publication --test-db --decision-id 47788a0a-f341-407a-96c3-9bdfc8d2e16c --as-of 2025-09-06 --transaction-source SYN-BANK --transaction-date 2025-09-06 --channel-source SYN-BANK --channel-date 2025-09-06 --transaction-type-source SYN-BANK --transaction-type-date 2025-09-06 --fx-rate-source SYN-BANK --fx-rate-date 2025-09-05 --customer-segment-history-source SYN-BANK --customer-segment-history-date 2025-09-05
```

The gate requires completed loads and evaluator results for the selected
extracts. Supply freshness and fact-to-mart reconciliation results through
`load-data-quality-results`. The gate also checks the selected transaction
snapshot for live source-to-fact discrepancies. The bank source must match
across transactions, both catalogues and segment history. FX can use a separate
source. The caller is responsible for
choosing extracts that cover the release. The command records an audit decision
and follows the sector gate's replay and exit-code conventions.

After migration 032, query `audit.channel_publication_pointer` by
`bank_source` and `fx_source`. The view returns the latest decision and
the five snapshot IDs from the last PASS or WARN for that source pair. A
BLOCKED decision raises `freshness_warning` and keeps the trusted IDs. The IDs
are NULL until the first trusted decision. Business date takes priority over
decision time, then decision UUID breaks ties.

Use `decide-customer-activity-publication` to evaluate the synthetic
customer activity product. Provide the expected dates for one bank source.

```shell
python -m banking_dw.cli decide-customer-activity-publication --test-db --decision-id 62d38205-65f8-492e-a0b8-e9fdd234bc59 --as-of 2025-09-06 --source SYN-BANK --transaction-date 2025-09-06 --customer-date 2025-09-05 --customer-segment-history-date 2025-09-05 --account-date 2025-09-05 --transaction-type-date 2025-09-06
```

The customer load must use the segment history selected for the release.
Provide the applicable evaluator results through `load-data-quality-results`,
including FRE-002 and REC-006. The gate also checks the selected transaction
snapshot for live REC-003 discrepancies. Replay and exit codes follow the
sector gate conventions.

After migration 033, query `audit.customer_activity_publication_pointer` by
`bank_source`. The view returns the latest decision and the five snapshot
IDs from the last PASS or WARN for that source. A BLOCKED decision raises
`freshness_warning` and retains those IDs. The trusted fields are NULL until
the first trusted decision. Use `trusted_decision_id` to determine whether
a trusted version is available. The warning indicates that the latest
decision was blocked, including when both decisions share a business date.
Business date takes priority over decision time, then decision UUID breaks ties.

Use `decide-portfolio-publication` to evaluate the synthetic loan portfolio
quality product.

```shell
python -m banking_dw.cli decide-portfolio-publication --test-db --decision-id 3de297b0-610b-4ca3-a34a-ce85d3405d3e --as-of 2025-05-31 --source SYN-BANK --fx-source SYN-FX --loan-date 2025-05-31 --loan-installment-date 2025-05-30 --loan-payment-date 2025-05-31 --loan-payment-allocation-date 2025-05-31 --customer-segment-history-date 2025-05-30 --fx-rate-date 2025-05-30
```

The selected installment, payment and allocation snapshots must belong to
the month-end fact's recorded inputs. Payment and allocation must also be
the pair recorded by the allocation fact loader. The gate checks live REC-004
and REC-005 discrepancies and requires evaluator evidence, including FRE-003
and REC-006. The caller supplies expected dates and evaluator coverage.
Replay and exit codes follow the sector gate conventions.

After migration 034, query `audit.portfolio_publication_pointer` by
`bank_source` and `fx_source`. The view shows the latest decision and the six
snapshot IDs from the last PASS or WARN for that source pair. A BLOCKED
decision raises `freshness_warning` and keeps the trusted IDs. Use
`trusted_decision_id` to determine whether a trusted version exists.
Business date takes priority over decision time, then decision UUID breaks ties.

After migration 015, publish a reviewed indicator catalogue with
`python -m banking_dw.cli load-indicator --catalogue path/to/indicators.yml --test-db`.
Use a globally unique internal code for each indicator. Namespace observation
codes by source so the observation fact can use the same internal codes.
The catalogue supplies all definition fields explicitly. The following is a
synthetic test definition.

```yaml
indicators:
  - indicator_code: "SYNTHETIC_TEST:RATE"
    effective_from: "2026-01-01"
    source_organization: SYNTHETIC_TEST
    source_series_code: MOCK_RATE
    indicator_name_tr: "Sentetik oran"
    indicator_name_en: "Synthetic rate"
    frequency_code: MONTHLY
    unit_code: PERCENT
    aggregation_semantics: AVERAGE
```

A batch may contain one definition per code. Codes omitted from a batch keep
their current definitions and periods. Use the date on which a changed
definition takes effect. An unchanged definition submitted on or after its
current start creates zero versions and leaves the existing period boundaries
in place. A changed definition must start after the current version's start.
Each published version retains its opening batch and records its closing batch
when superseded. Replaying any published catalogue, including one since
superseded, returns `REPLAYED` with zero inserts and closures. The catalogue hash
uses normalized dates and code order.

Look up the definition for an observation date using
`indicator_code = :code AND effective_from <= :observation_date AND :observation_date < effective_to`.
WF-1 continues to exercise its existing synthetic source and dimension loaders.
Indicator definitions are published through the separate catalogue command.

### Daily FX rates

After migration 016, load a completed, quarantine-free `src_fx_rate` staging snapshot:

```powershell
python -m banking_dw.cli load-fx-rates --test-db --snapshot-id <fx-snapshot-id>
```

MAP-018 resolves dates and currencies to existing warehouse keys and copies the exact
`numeric(20,10)` rate and source publication instant into `dw.fact_fx_rate_daily`.
The grain is observation date, currency and rate type. Rates must be positive and TRY
must equal one. Only `MID` observations on business dates in the synthetic calendar
are eligible for fallback. The flag records eligibility at the observation date.

The load reports the matched and inserted row counts. Replaying a successful snapshot
returns `REPLAYED` with zero inserts. An identical observation from a different snapshot
also preserves the first snapshot and source row. A conflicting observation, missing
dimension member, or failed staging reconciliation rejects the entire load.
The loader requires PostgreSQL `READ COMMITTED` isolation so each waiting load can
see the preceding load's committed observations after acquiring the transaction lock.

### Daily account balances

After migration 017, load the historical account, customer, product and branch
dimensions, currency keys and the required daily FX rates. Then publish the
reconciled `src_daily_account_balance` staging snapshot:

```powershell
python -m banking_dw.cli load-account-balances --test-db --snapshot-id <balance-snapshot-id>
```

The synthetic fact has one row per account, balance date and currency. Historical
dimension keys resolve on the balance date. The loader uses a same-day MID rate
when available and otherwise the latest eligible prior business-day MID rate at
most five calendar days old. TRY balances use one with the balance date as the
rate date. The fact retains the original amounts, the actual rate date and both
TRY amounts rounded to two decimal places.

The loader rejects the whole snapshot on staging, lifecycle, currency, dimension,
rate or published-balance conflicts. Successful replays insert zero rows.
Equivalent revisions retain the first snapshot, source row and chosen rate date,
including when newer FX observations become available.

The synthetic KPI-001 golden test checks total deposits at the warehouse fact
grain for 2025-09-30. The expected total is 233.23 TRY from two eligible accounts.
The test checks original-currency ledger totals, the prior business-day MID rate,
the account's historical deposit classification, month-end selection across two
months, rejected inputs, and stable valuation on replay. A test-only SQL query
applies the month-end filters to the published warehouse facts.

### Transaction events

After applying the transaction fact migrations, load currency, daily FX and the
historical account, customer, branch, product, channel and transaction type
dimensions. Publish the reconciled synthetic `src_transaction` snapshot:

```powershell
python -m banking_dw.cli load-transactions --test-db --snapshot-id <transaction-snapshot-id>
```

The fact stores one row per source system and transaction ID. Successful,
failed, cancelled and reversal events retain their IDs, timestamps, amounts
and direction. Historical keys resolve on the Istanbul event date. TRY uses a
rate of one. Other currencies use same-day MID or the latest eligible prior
business-day MID within five calendar days.

A reversal must match a successful original in the same or an already published
snapshot. Its original ID supports reversal exclusion at the reporting cutoff.
The fact's base eligibility counts successful, customer-initiated events of a
financial, KPI-eligible type. The historical channel key carries the digital
classification used by the planned monthly mart.

Staging discrepancies, invalid reversals, missing reference data and conflicting
published events reject the entire snapshot. Replays and equivalent revisions
preserve the original lineage and FX selection with zero inserts.

The synthetic KPI-006 golden test counts four distinct customers for October
2–31, 2025, inclusive, using Istanbul business dates. A customer with activity
across two accounts and two historical customer keys counts once. The reference
query excludes ineligible events and originals reversed by the report cutoff.
A customer with another eligible transaction remains active. A reversal at 00:00
Istanbul time on November 1 affects that day's count of three. The October 31
count stays at four. An unknown source returns zero. Replaying the extracts
inserts zero rows and preserves the original fact lineage.

The synthetic KPI-007 golden test uses a reference query over eligible
transaction counts. For September 5–6, 2025, five transactions remain after
excluding an original reversed by the cutoff. Two are digital, yielding 40%.
The same `MOBILE` code is assisted on September 5 and digital on September 6.
The fact uses the channel version valid on each Istanbul business date. Branch
and ATM activity contributes to the denominator. The end date also serves as
the reversal cutoff. Extending it to September 7 adds an Internet transaction
and excludes a branch transaction reversed that day, yielding 60%. A period
with zero eligible transactions yields SQL `NULL`. Replaying both extracts
inserts zero rows and preserves fact lineage.

The synthetic KPI-009 golden test checks eligible transaction counts and
positive gross TRY amounts. For September 5–6, 2025, Istanbul business dates,
four eligible transactions total 31.79 TRY. Two USD transactions contribute
4.54 TRY after conversion and rounding on each fact row. Channel and status
breakdowns reconcile to the same count and amount in the reference query.
Failed, cancelled, fee and system events are excluded, along with originals
reversed by the cutoff. A September 7 reversal leaves the earlier result
intact. Extending the cutoff to September 7 yields four transactions and
29.29 TRY. A later FX rate applies to a new transaction on the same business
date. Equivalent revisions and replays retain the original transactions' rates
and lineage with zero inserts.

### Month-end loan balances

Apply migration 020, load the daily loan dimension and its status events through
the calendar month-end, and stage that source's daily installment, payment and
allocation snapshots over the same history. Empty activity days require staged
empty extracts. Load the historical customer, product and branch dimensions,
currency keys and required daily FX rates before publishing the synthetic fact:

```powershell
python -m banking_dw.cli load-loan-monthly --test-db --snapshot-id <month-end-loan-snapshot-id>
```

The fact has one row per loan at calendar month-end. Outstanding principal
subtracts allocated principal and write-offs from disbursed principal. Days past
due start from the oldest installment due before month-end whose unpaid principal
plus interest exceeds 0.01 in the source currency. Closed and written-off loans
retain their status with zero balance and delinquency. The source does not provide
accrued interest, so the fact stores that measure as NULL.

The first load records the input snapshot IDs and the FX date. Replays use those
inputs, verify the published dimension keys and valuation, and insert zero rows.
The loader uses the original synthetic installment schedule and recalculates
from origination through month-end. It rejects missing daily inputs, allocation
mismatches, missing historical keys and missing eligible FX as a single batch.

The synthetic KPI-002 golden test checks the May 2025 gross loan balance using
a test-only query over the published monthly facts. The two active loans total
280.00 TRY after principal collections. The test checks that interest and fees
stay outside principal, closed and written-off loans retain zero balances, and
June activity, a later FX rate and a revised allocation leave the published
May result and its lineage intact.

The synthetic KPI-003 golden test uses a reference query over the two warehouse
facts for the same source and month-end. On May 31, 2025, outstanding principal
of active loans totals 300.00 TRY and eligible deposits total 200.00 TRY. The test
expects a loan-to-deposit ratio of 1.50 (150%) using the May 30 MID rate for USD
and the May account status. An absent or zero deposit total yields SQL `NULL`.
Both fact loads replay with zero inserts and preserve the ratio.

The synthetic KPI-004 golden test checks PAR30 with a reference query over the
monthly loan fact. On June 30, 2025, the 30-day past-due loan has 90 USD remaining
after a partial payment, worth 180.00 TRY at the June MID rate. This is 50% of
the 360.00 TRY active portfolio. The 29-day past-due loan stays in the denominator,
and the written-off loan is excluded. May's active portfolio yields 0%, an empty
source yields SQL `NULL`, and replay inserts zero rows.

The synthetic KPI-005 golden test checks the project's 90-day NPL threshold
with a reference query over the monthly loan fact. On August 31, 2025, the 90-
and 91-day past-due loans contribute 240.00 TRY of outstanding principal to a
400.00 TRY active portfolio, yielding an NPL ratio of 60%. The 90-day loan retains
90 USD after a partial payment, worth 180.00 TRY at the August 29 MID rate.
PAR30 includes the 89-, 90- and 91-day loans, totaling 390.00 TRY. The active
portfolio excludes the written-off loan. June and July yield 0% NPL, an empty
source yields SQL `NULL`, and replay inserts zero rows.

The synthetic KPI-008 golden test compares consecutive calendar month-ends
in separate deposit and loan series. From May to June 2025, deposits rise
from 200.00 to 250.00 TRY (25%) and active loan principal falls from 300.00 to
240.00 TRY (-20%). Currency contributions use TRY equivalents, including FX
valuation effects. For August, growth is SQL `NULL` while July's balances are
missing and again after they are published at zero. The published zero balances
yield absolute changes of 200.00 TRY for deposits and 60.00 TRY for loans. The
new EUR loan accounts for the entire August loan change.

### Loan payment allocations

Apply migrations 021–022 and stage the synthetic payment and allocation extracts for
the same source and date. Load the original installment extract, payment-date
dimensions and eligible daily FX rates. Publish any referenced transactions
before publishing the payment allocations:

```powershell
python -m banking_dw.cli load-loan-payment-allocations --test-db --payment-snapshot-id <payment-id> --allocation-snapshot-id <allocation-id>
```

The fact grain is source system, payment ID and allocation sequence. Principal,
interest and fees are retained separately. The sum is reconciled to the payment
total within 0.01 in its original currency, the same tolerance used by the
month-end loan loader. A provided transaction must be successful and match the
payment date, customer, currency and amount. Payments without a transaction
reference leave the account key empty. Each referenced transaction identifies
one payment. Allocated principal and interest cannot exceed the original
installment schedule. TRY values are rounded per allocation row.

The first publish retains payment, allocation and installment row lineage and
the actual FX date. Replaying that input pair inserts zero rows. A different
pair for an already published day requires correction review.

### External indicator observations

After migration 023, publish the dated indicator definitions and stage a
`src_macro_indicator` or `src_sector_benchmark` snapshot. Then load the snapshot:

```powershell
python -m banking_dw.cli load-external-indicators --test-db --snapshot-id <observation-snapshot-id>
```

The fact separates source systems and datasets and retains each observation
revision, value, unit, source label and publication timestamp. The definition
resolves on the observation date and must agree with the supplied unit. Both
dates must exist in the date dimension. The publication date key uses Istanbul
local time. Use distinct namespaced indicator codes for series whose definitions
or units differ, even when the upstream sources use the same short code.

`dw.v_external_indicator_observation` exposes the highest loaded revision per
source, dataset, indicator and observation date as `is_latest_revision`. For a
historical reporting cutoff, filter the fact by publication timestamp before
choosing the highest available revision. A replay or equivalent snapshot
preserves the original lineage and inserts zero rows. A conflicting revision,
missing definition or quarantined row rejects the snapshot.

The test data uses synthetic source labels. Publishing observations through
this command does not download external series.

### Data quality score

The synthetic KPI-010 golden test calculates the severity-weighted mean of rule
pass rates from `dw.fact_data_quality_result` for each dataset and pipeline run.
Critical, High and Medium rules have weights 5, 3 and 1. Unevaluated rules
contribute zero weight to both the numerator and denominator. Two synthetic
runs score 99.30%. The run with a critical failure returns `BLOCKED` in the
reference query, and the other returns `WARN` for non-blocking failures. A High
failure above its tolerance returns `BLOCKED` at 99.60%. The clean run scores
100%, and the unevaluated run has no score or decision in the test query.
Replays insert zero rows and preserve the evidence.

### Banking KPIs in dbt

From the repository root, set up the reporting environment once:

```shell
uv venv --python 3.12 dbt/.venv
uv pip install --python dbt/.venv -r dbt/requirements.txt
```

With the main project Python environment active and the test warehouse migrations
applied, run `python scripts/build_dbt.py --test-db`. The first KPI golden test
in each integration test process runs the same full build and shares its result
with the remaining KPI tests. Both runs use the local reporting environment.

The command verifies the Compose test cluster on localhost port 55432 and builds
`analytics_test.kpi_001_monthly_deposits`. Each row reports the eligible account
count and synthetic TRY ledger balance for one source system and calendar month
end. A source and month with no eligible balance has no row. The view uses the
historical account and product keys and the converted balance stored on the fact.

`analytics_test.kpi_002_monthly_gross_loan_balance` reports the eligible loan
count and synthetic TRY outstanding principal for each source system and
calendar month end with eligible loans. It uses the active status and the
converted principal stored on each monthly loan snapshot.
The REC-006 dbt test reconciles the view to the loan fact by source system
and month end. It requires equal loan counts and allows a TRY difference up
to the greater of 0.01 TRY or one hundred-millionth of the expected amount.
Missing or unexpected months, duplicate mart rows, and null mart amounts fail the test.

`analytics_test.kpi_003_monthly_loan_to_deposit_ratio` matches those two views
by source system and calendar month end. It retains months with either balance
and returns a null ratio when either balance is missing or deposits are zero.
The ratio is a fraction, so 1.50 represents 150%.

`analytics_test.kpi_004_monthly_par30` reports the gross loan balance, the
outstanding TRY principal of active loans at least 30 days past due, and their
ratio for each source system and calendar month end with eligible loans. The
ratio is null when the gross loan balance is zero. The synthetic June 2025
golden result is 180.00 TRY at risk out of 360.00 TRY, or 50%.

`analytics_test.kpi_005_monthly_npl` reports the gross loan balance and the
outstanding TRY principal of active loans at least 90 days past due for each
source system and calendar month end with eligible loans. It divides those
balances to calculate NPL and returns a null ratio when the gross balance is
zero. The synthetic August 2025 golden result is 240.00 TRY out of 400.00 TRY,
or 60%. The dbt reconciliation test checks that NPL stays within PAR30 and
that both views report the same gross loan balance.

`analytics_test.kpi_006_daily_active_customers` counts distinct business
customers with an eligible transaction in the 30 Istanbul calendar days ending
on each report date. A reversal excludes its original starting on the reversal
date. Each source has one row per day between its first and last recorded
transaction dates, including days with zero active customers. Filter to calendar
month ends for monthly reporting. The synthetic October 31, 2025 golden result
is four active customers.

`analytics_test.kpi_007_digital_transaction_counts` provides synthetic counts
by source system, original transaction date and reversal date. It uses the
channel version attached to the original transaction. To calculate the share
for any range in the Istanbul calendar, sum the counts with the range end as
the reversal cutoff, then divide. For example:

```sql
select
    coalesce(sum(digital_transaction_count), 0) as digital_count,
    coalesce(sum(eligible_transaction_count), 0) as eligible_count,
    sum(digital_transaction_count) / nullif(sum(eligible_transaction_count), 0)
        as digital_transaction_share
from analytics_test.kpi_007_digital_transaction_counts
where source_system = 'YOUR_SYNTHETIC_SOURCE'
  and transaction_date between date '2025-09-05' and date '2025-09-06'
  and (reversal_date is null or reversal_date > date '2025-09-06');
```

The share is null when the selected range has no eligible transactions. In
the synthetic golden scenario, September 5–6 has two digital transactions
out of five, or 40%.

`analytics_test.kpi_008_monthly_balance_growth` reports synthetic TRY balances,
absolute change and growth for each source system, calendar month end and
balance type (`DEPOSIT` or `LOAN`). A row is present when either the current or
immediately preceding month end has an observed balance. A published loan
snapshot with no active, non-written-off principal contributes zero. Growth
is null if either balance is missing or the previous balance is zero.
In the synthetic June 2025 scenario deposits grew from 200 to 250 TRY (25%)
and loans declined from 300 to 240 TRY (−20%).

`analytics_test.kpi_009_daily_transaction_activity` reports synthetic eligible
counts and gross TRY amounts by source system, Istanbul transaction date,
reversal date, channel and status. Gross amounts sum the unsigned TRY values
already stored for individual transactions. Apply the report end date as the
reversal cutoff inside each sum to retain zero-valued channel and status groups.

```sql
select
    coalesce(sum(eligible_transaction_count) filter (where reversal_date is null
        or reversal_date > date '2025-09-06'), 0) as transaction_count,
    coalesce(sum(gross_amount_try) filter (where reversal_date is null
        or reversal_date > date '2025-09-06'), 0) as gross_amount_try
from analytics_test.kpi_009_daily_transaction_activity
where source_system = 'YOUR_SYNTHETIC_SOURCE'
  and transaction_date between date '2025-09-05' and date '2025-09-06';
```

The synthetic golden scenario yields four transactions and 31.79 TRY for
September 5–6, and four transactions and 29.29 TRY through September 7.

`analytics_test.kpi_010_data_quality_score` reports one synthetic row per
pipeline run and dataset with recorded rule results. The score weights each
evaluated rule's pass rate by the severity weight stored with that result.
The view reports `BLOCKED` when any result blocks publication, `WARN` when
there are only non-blocking failures, and `PASS` when all evaluated rules pass.
It lists blocking rule codes in sorted order. When all recorded rules are
unevaluated, the score and decision are null. The synthetic golden scenario
produces 99.30% for both a blocked run and a run with warnings.

The original project archive contains the local Git history starting with the Week 1 design snapshot.
