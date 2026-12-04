# Experiment results

Accuracy uses completed tasks. Baseline comparisons appear after both runs finish.
Token totals use provider-reported input usage. See `summary.csv` for missing usage and `interruptions.csv` for interrupted attempts.

| Dataset | Configuration | Completed | Accuracy % | Tool calls | Model requests | Input tokens | Completion s | Reuse overhead s | Token savings % | Time savings % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hosts | baseline | 1/2 | 100.00 | 11 | 12 | 37497 | 8.79 | 0.00 | — | — |
| hosts | task-only | 0/2 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| hosts | content-only | 0/2 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| hosts | combined | 0/2 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | baseline | 1/2 | 100.00 | 11 | 12 | 37497 | 8.79 | 0.00 | — | — |
| ALL | task-only | 0/2 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | content-only | 0/2 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | combined | 0/2 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
