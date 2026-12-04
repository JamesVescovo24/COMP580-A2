# Experiment results

Accuracy uses completed tasks. Baseline comparisons appear after both runs finish.
Token totals use provider-reported input usage. See `summary.csv` for missing usage and `interruptions.csv` for interrupted attempts.

| Dataset | Configuration | Completed | Accuracy % | Tool calls | Model requests | Input tokens | Completion s | Reuse overhead s | Token savings % | Time savings % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tickets | baseline | 24/70 | 91.67 | 239 | 263 | 1368709 | 609.27 | 0.00 | — | — |
| tickets | task-only | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| tickets | content-only | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| tickets | combined | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| citations | baseline | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| citations | task-only | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| citations | content-only | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| citations | combined | 0/70 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| hosts | baseline | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| hosts | task-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| hosts | content-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| hosts | combined | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| configs | baseline | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| configs | task-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| configs | content-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| configs | combined | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| code | baseline | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| code | task-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| code | content-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| code | combined | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| threads | baseline | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| threads | task-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| threads | content-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| threads | combined | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| revisions | baseline | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| revisions | task-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| revisions | content-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| revisions | combined | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| logs | baseline | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| logs | task-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| logs | content-only | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| logs | combined | 0/40 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | baseline | 24/380 | 91.67 | 239 | 263 | 1368709 | 609.27 | 0.00 | — | — |
| ALL | task-only | 0/380 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | content-only | 0/380 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
| ALL | combined | 0/380 | — | 0 | 0 | 0 | 0.00 | 0.00 | — | — |
