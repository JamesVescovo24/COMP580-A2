# Experiment results

Accuracy uses completed tasks. Baseline comparisons appear after both runs finish.
Token totals use provider-reported input usage. See `summary.csv` for missing usage and `interruptions.csv` for interrupted attempts.

| Dataset | Configuration | Completed | Accuracy % | Tool calls | Model requests | Input tokens | Completion s | Reuse overhead s | Token savings % | Time savings % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tickets | baseline | 5/5 | 80.00 | 45 | 50 | 426493 | 89.64 | 0.00 | 0.00 | 0.00 |
| tickets | task-only | 5/5 | 100.00 | 49 | 54 | 376699 | 97.48 | 0.08 | 11.68 | -8.75 |
| tickets | content-only | 5/5 | 60.00 | 42 | 47 | 297213 | 36.77 | 0.18 | 30.31 | 58.98 |
| tickets | combined | 5/5 | 80.00 | 42 | 47 | 269566 | 98.33 | 0.28 | 36.79 | -9.70 |
| citations | baseline | 5/5 | 80.00 | 65 | 69 | 746447 | 164.63 | 0.00 | 0.00 | 0.00 |
| citations | task-only | 5/5 | 100.00 | 39 | 42 | 224184 | 41.60 | 0.15 | 69.97 | 74.73 |
| citations | content-only | 5/5 | 80.00 | 58 | 63 | 487236 | 174.69 | 0.53 | 34.73 | -6.11 |
| citations | combined | 5/5 | 80.00 | 40 | 43 | 324576 | 102.66 | 0.51 | 56.52 | 37.64 |
| hosts | baseline | 5/5 | 100.00 | 46 | 51 | 376178 | 165.32 | 0.00 | 0.00 | 0.00 |
| hosts | task-only | 5/5 | 100.00 | 36 | 40 | 159512 | 104.39 | 0.12 | 57.60 | 36.86 |
| hosts | content-only | 5/5 | 100.00 | 46 | 51 | 257770 | 155.13 | 0.45 | 31.48 | 6.16 |
| hosts | combined | 5/5 | 100.00 | 40 | 43 | 316891 | 127.66 | 0.59 | 15.76 | 22.78 |
| configs | baseline | 5/5 | 100.00 | 47 | 52 | 243161 | 122.12 | 0.00 | 0.00 | 0.00 |
| configs | task-only | 5/5 | 100.00 | 10 | 11 | 32937 | 17.98 | 0.12 | 86.45 | 85.28 |
| configs | content-only | 5/5 | 100.00 | 49 | 54 | 275368 | 178.96 | 0.46 | -13.25 | -46.54 |
| configs | combined | 5/5 | 100.00 | 11 | 12 | 39693 | 20.50 | 0.12 | 83.68 | 83.21 |
| code | baseline | 5/5 | 100.00 | 51 | 56 | 382717 | 150.90 | 0.00 | 0.00 | 0.00 |
| code | task-only | 5/5 | 100.00 | 48 | 52 | 572913 | 98.28 | 0.08 | -49.70 | 34.87 |
| code | content-only | 5/5 | 100.00 | 57 | 62 | 588064 | 163.23 | 0.67 | -53.66 | -8.17 |
| code | combined | 5/5 | 100.00 | 44 | 48 | 508629 | 113.92 | 0.62 | -32.90 | 24.51 |
| threads | baseline | 5/5 | 100.00 | 72 | 77 | 812153 | 207.12 | 0.00 | 0.00 | 0.00 |
| threads | task-only | 5/5 | 100.00 | 37 | 40 | 291993 | 48.44 | 0.12 | 64.05 | 76.61 |
| threads | content-only | 5/5 | 100.00 | 52 | 57 | 497298 | 115.61 | 0.58 | 38.77 | 44.18 |
| threads | combined | 5/5 | 100.00 | 41 | 43 | 437587 | 83.21 | 0.46 | 46.12 | 59.82 |
| revisions | baseline | 5/5 | 100.00 | 56 | 61 | 456922 | 158.10 | 0.00 | 0.00 | 0.00 |
| revisions | task-only | 5/5 | 60.00 | 54 | 58 | 568536 | 102.52 | 0.08 | -24.43 | 35.15 |
| revisions | content-only | 5/5 | 80.00 | 65 | 70 | 523567 | 170.80 | 0.63 | -14.59 | -8.03 |
| revisions | combined | 5/5 | 80.00 | 52 | 56 | 559810 | 149.79 | 0.91 | -22.52 | 5.26 |
| logs | baseline | 5/5 | 100.00 | 47 | 52 | 391927 | 85.11 | 0.00 | 0.00 | 0.00 |
| logs | task-only | 5/5 | 100.00 | 30 | 33 | 167956 | 59.26 | 0.09 | 57.15 | 30.38 |
| logs | content-only | 5/5 | 100.00 | 49 | 54 | 414887 | 260.71 | 0.48 | -5.86 | -206.32 |
| logs | combined | 5/5 | 100.00 | 32 | 35 | 144761 | 94.39 | 0.21 | 63.06 | -10.90 |
| ALL | baseline | 40/40 | 95.00 | 429 | 468 | 3835998 | 1,142.93 | 0.00 | 0.00 | 0.00 |
| ALL | task-only | 40/40 | 95.00 | 303 | 330 | 2394730 | 569.93 | 0.84 | 37.57 | 50.13 |
| ALL | content-only | 40/40 | 90.00 | 418 | 458 | 3341403 | 1,255.90 | 3.97 | 12.89 | -9.88 |
| ALL | combined | 40/40 | 92.50 | 302 | 327 | 2601513 | 790.47 | 3.69 | 32.18 | 30.84 |
