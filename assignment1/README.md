# Assignment 1 · Equipment rentals

This synthetic database describes a fictional equipment operator. Four Delhi NCR branches own serialized equipment. Customers reserve equipment for bounded rental periods. Each booking embeds item rates and its status history, which are typically read with the booking. References point to shared customer, branch and asset records. Rates in a line describe the quote at booking time.

| Collection | Grain | Documents |
|---|---|---:|
| branches | Branch | 4 |
| customers | Customer | 600 |
| assets | Serialized asset | 168 |
| raw_bookings | Booking as generated | 2,000 |
| bookings | Clean booking | 2,000 |
| workflow_checks | Temporary controlled test | 0 after test |

    customers._id ← bookings.customerId
    branches._id  ← bookings.branchId and assets.branchId
    assets._id    ← bookings.lines[].assetId
    bookings embeds lines[] and history[]

## Reproduce

Run from the repository root with Python 3.10+, MongoDB 8.0+ and mongosh. Use an empty assignment database. To repeat the run in a new database, set BDMA_DB_NAME to bdma_075019_a1_review. The runner rejects nonempty targets. For an authenticated Atlas server, use a local environment variable or the mongosh password prompt.

    python assignment1/scripts/generate.py
    mongosh mongodb://127.0.0.1:27017/ --norc --file assignment1/scripts/run.js
    python assignment1/scripts/reconcile.py

## Results

MongoDB standardized 999 channel strings, represented 80 unspecified channels as null and stored all booking and history dates as BSON dates. The two booking collections each have 2,000 records. The audit found zero duplicate booking IDs, invalid references, overlaps and charge mismatches. It retained 233 bookings quoted above INR 5,000. Schema and unique-index tests returned rejection codes 121 and 11000. CRUD tests left the scratch collection empty. Independent Python verification passed 17 of 17 checks.

Delhi handled 782 bookings. The pressure washer category led the simulated completed rentals by booked asset-days (1,040). Faridabad had 31 cancellations out of 235 bookings (13.19%). These outputs describe a fictional scenario. Amounts are quoted charges, and the dataset records no realized receipts.

[Raw data](data/raw_dataset/) · [Dictionary](data/data_dictionary.csv) · [Audit](results/audit.json) · [Cleaning log](results/cleaning_log.csv) · [Query output](results/queries.json) · [Reconciliation](results/reconciliation.json) · [Compass evidence](screenshots/) · [Detailed PDF](reports/Assignment_1_Report.pdf) · [One-page PDF](reports/Assignment_1_One_Page_Report.pdf)

**AI use.** OpenAI Codex assisted with design, synthetic data generation, MongoDB scripts, validation, interpretation and documentation.
