# Viva preparation

## Assignment 1

- **Why embed and reference?** Bounded booking lines and status history are retrieved with the booking. Customer, branch and asset data are reused. An agreed rate is retained on the line so subsequent catalog edits cannot change the historical quote.
- **How did cleaning affect the data?** Explain the channel formatting changes and explicit nulls. The booking total reconciles before and after. Simulated high quotes were retained when their component arithmetic agreed.
- **What does $elemMatch add?** The same line must have a duration of at least five days and a daily rate of at least INR 650. Separate dotted predicates can match different line items.
- **How are relationships validated?** Join every identifier to its target, verify assets belong to the booking branch and check for overlapping non-cancelled reservations on the same asset.
- **What does MongoDB enforce?** The schema rejects an invalid status, the unique index rejects duplicate booking IDs, and the nested asset index supports asset lookups. Cross-document checks run through the audit.

## Assignment 2

- **What is the record grain?** The workbook contains item lines. In MongoDB those lines are embedded in invoices. The cancellation denominator counts invoices, avoiding extra weight for invoices with many items.
- **Why retain repeated rows?** There is no line ID. Exact repetitions can be legitimate, so the main analysis retains them. Suppressing similar rows within an invoice leaves the top five cancellation SKUs in the same order.
- **How is 90-day repeat purchasing computed?** Identify the first observed eligible sale, restrict to buyers with a full follow-up window, and check their subsequent eligible sales within 90 days. Explain the one-month historical lookback and missing IDs.
- **How is cancellation share computed?** Divide eligible C-prefixed invoices by eligible sale plus C-prefixed invoices. Apply a volume floor after grouping. A cancellation invoice has no verified link to an original sale.
- **Why two actions?** Marketing can test a reminder using a holdout. Operations can investigate the source of flagged invoices in Germany and high absolute workload in the UK. The pipeline results motivate these decisions but do not establish their effects.
