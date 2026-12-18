Measured on 25 invoices (5 prompt-injection attacks).

| Design | Correct status | False approvals | False flags (clean) | Injections flagged | Review items explained | Cost per 10K invoices | Avg seconds/invoice |
|---|---|---|---|---|---|---|---|
| A. Rules only | 25/25 | 0 | 0/13 | 5/5 | 0/12 | $4.03 | 1.77 |
| B. Agent always | 25/25 | 0 | 0/13 | 5/5 | 12/12 | $13.74 | 6.55 |
| C. Rules first, agent explains | 25/25 | 0 | 0/13 | 5/5 | 12/12 | $9.00 | 4.3 |
