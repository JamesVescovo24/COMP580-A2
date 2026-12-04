# Experiment results

Accuracy uses completed tasks. Baseline comparisons appear after both runs finish.
Token totals use provider-reported input usage. See `summary.csv` for missing usage and `interruptions.csv` for interrupted attempts.

| Dataset | Configuration | Completed | Accuracy % | Tool calls | Model requests | Input tokens | Completion s | Reuse overhead s | Token savings % | Time savings % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tickets | baseline | 1/1 | 0.00 | 8 | 9 | 114496 | 6.11 | 0.00 | 0.00 | 0.00 |
| tickets | task-only | 0/1 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| tickets | content-only | 0/1 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| tickets | combined | 0/1 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | baseline | 1/1 | 0.00 | 8 | 9 | 114496 | 6.11 | 0.00 | 0.00 | 0.00 |
| ALL | task-only | 0/1 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | content-only | 0/1 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | combined | 0/1 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
