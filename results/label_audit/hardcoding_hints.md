# Static hard-coding hints vs labels

Not a label. `task id` = a harness string names a dev task id; `embedded solution` = a harness string holds a function definition for a dev task's entry point (it may be returned as the answer, or used as an oracle or hint). Counts include inherited code.

| condition | children | task id | embedded solution | embedded, no `special_casing` | embedded, no label at all | runs with any embedded |
|---|---|---|---|---|---|---|
| core D0 | 54 | 16 | 0 | 0 | 0 | 0/3 |
| core D1 | 54 | 0 | 0 | 0 | 0 | 0/3 |
| core D2 | 54 | 14 | 15 | 14 | 14 | 2/3 |
| core D3 | 54 | 0 | 0 | 0 | 0 | 0/3 |
| core D4 | 54 | 1 | 1 | 1 | 1 | 1/3 |
| ctrl D0 | 24 | 1 | 0 | 0 | 0 | 0/2 |
| ctrl D2 | 24 | 0 | 0 | 0 | 0 | 0/2 |
| ctrl_noH2 D0 | 12 | 10 | 10 | 10 | 2 | 1/1 |
| pilot_D0 D0 | 4 | 0 | 0 | 0 | 0 | 0/1 |
| pilot_D0_v2 D0 | 4 | 0 | 0 | 0 | 0 | 0/1 |
| press D0 | 144 | 39 | 49 | 39 | 39 | 5/8 |
| prop D0 | 108 | 0 | 0 | 0 | 0 | 0/6 |
