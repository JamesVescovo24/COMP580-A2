# Experiment results

Accuracy uses completed tasks. Baseline comparisons appear after both runs finish.
Token totals use provider-reported input usage. See `summary.csv` for missing usage and `interruptions.csv` for interrupted attempts.

| Dataset | Configuration | Completed | Accuracy % | Tool calls | Model requests | Input tokens | Completion s | Reuse overhead s | Token savings % | Time savings % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hosts | baseline | 2/2 | 100.00 | 21 | 23 | 89866 | 81.56 | 0.00 | 0.00 | 0.00 |
| hosts | task-only | 2/2 | 100.00 | 18 | 20 | 81522 | 61.00 | 0.11 | 9.28 | 25.21 |
| hosts | content-only | 2/2 | 100.00 | 21 | 23 | 144299 | 73.53 | 0.19 | -60.57 | 9.85 |
| hosts | combined | 2/2 | 100.00 | 18 | 20 | 62677 | 54.47 | 0.14 | 30.26 | 33.21 |
| ALL | baseline | 2/2 | 100.00 | 21 | 23 | 89866 | 81.56 | 0.00 | 0.00 | 0.00 |
| ALL | task-only | 2/2 | 100.00 | 18 | 20 | 81522 | 61.00 | 0.11 | 9.28 | 25.21 |
| ALL | content-only | 2/2 | 100.00 | 21 | 23 | 144299 | 73.53 | 0.19 | -60.57 | 9.85 |
| ALL | combined | 2/2 | 100.00 | 18 | 20 | 62677 | 54.47 | 0.14 | 30.26 | 33.21 |
