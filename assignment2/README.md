# Assignment 2 · Online retail

**Source.** Daqing Chen (2012), [Online Retail II](https://doi.org/10.24432/C5CG6D), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The unchanged workbook contains 1,067,371 transaction lines. Calendar 2010 is the reporting period. December 2009 provides the available lookback. The source timestamps are stored with a consistent UTC label to preserve their original wall-clock readings.

MongoDB groups lines into an invoice document and retains the original item descriptions. An identified invoice references a customer ID. Merchandise line items reference a product by stock code. There are 29,712 clean invoice documents with 565,453 embedded lines across the loaded period, 4,410 customers and 4,435 products. Conflicting non-missing invoice headers led to the exclusion of 2,489 lines from 41 invoices. Exact repeated source rows were retained because no source line ID was available. The cleaned report year contains 27,383 invoices before analytical eligibility filters.

    customers._id ← invoices.customerId (nullable)
    products._id  ← invoices.lines[].stockCode (merchandise only)
    invoices embeds lines[]

## Decisions and results

| Decision | KPI definition and result |
|---|---|
| Where should marketing test a second-purchase campaign? | 1,178 of 2,598 identified first-observed 2010 buyers with 90 days of follow-up had a later qualifying purchase within 90 days (45.34%). May had 94 of 255 (36.86%) versus January's 196 of 368 (53.26%). |
| Where should operations investigate cancellation workload? | 3,905 eligible C-prefixed invoices divided by 23,492 eligible sale and cancellation invoices (16.62%). Germany had 148 of 468 (31.62%) and led qualifying markets at floors of 50, 100 and 200 invoices. The UK had the highest workload at 3,502 flagged invoices. |

Test a repeat-purchase reminder with an eligible UK cohort and measure 90-day repeats against a holdout. Sample German cancellation records for process patterns and separately plan for UK workload. SKU 22423 led the qualifying cancellation lines. The five top SKUs retained their order when matching cancellation lines within an invoice were suppressed. The dataset has no reliable link between cancellation and originating invoice, no reason codes and incomplete customer identification. The 90-day calculation uses strict later timestamps and the loaded December 2009 baseline to avoid some previously observed buyers. The first observed purchase may still follow earlier unobserved purchases. The merchandise rule is a five-digit code with up to three trailing letters, and excludes administrative codes alongside some potential atypical SKU codes. Python passed 18 of 18 checks.

## Reproduce

From the repository root, use Python 3.11+, an empty MongoDB 8.0+ database and mongosh. For a new run, set BDMA_DB_NAME to bdma_075019_a2_review. The original workbook and attribution are in data/raw_dataset. The runner uses calendar 2010 outputs and retains the December 2009 baseline in the staging set. Never commit an authenticated connection URI.

    python -m pip install openpyxl
    python assignment2/scripts/prepare.py
    mongosh mongodb://127.0.0.1:27017/ --norc --file assignment2/scripts/run.js
    python assignment2/scripts/reconcile.py

The runnable pipelines are in scripts/analytics.js. In mongosh, select the Assignment 2 database and load that file. Then use db.invoices.aggregate(retailAnalysis.pipelines.repeatByMonth) or a different named pipeline from the file.

[Source workbook](data/raw_dataset/) · [Dictionary](data/data_dictionary.csv) · [Preparation audit](results/preparation.json) · [Cleaning log](results/cleaning_log.csv) · [Pipeline outputs](results/analytics.json) · [Validation](results/validation.json) · [Reconciliation](results/reconciliation.json) · [Compass evidence](screenshots/) · [Detailed PDF](reports/Assignment_2_Report.pdf) · [One-page PDF](reports/Assignment_2_One_Page_Report.pdf)

**AI use.** OpenAI Codex assisted with source evaluation, data preparation, aggregation pipelines, cross-checks, interpretation and report preparation.
