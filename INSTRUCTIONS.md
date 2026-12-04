# Assignment 2 experiment instructions

## Set up in WSL

1. Open your WSL distribution and run these commands in its Bash terminal. The path below points to the current checkout on the Windows `C:` drive. If you cloned the repository elsewhere, use that checkout's WSL path.

   ```bash
   cd /mnt/c/Users/jgves/Documents/Coding/Prob/A2/Assignment2_COMP_580
   python3 --version
   ```

   Use Linux Python 3.13 or later. If `python3` points to an older version and you have `python3.13` installed, use `python3.13` in the commands below. The runner and the provided harness use the Python standard library.

NOTE: Running on WSL is very slow starting out, however running on PoweShell led to multiple silent errors.

2. Keep the provided `Spartacus` checkout alongside the assignment checkout. The runner discovers it at `../Spartacus` automatically. An installed `spartacus` package in your WSL Python environment also works.

3. Use the `.env` file in the assignment root. If it already contains your Gemini API key, the WSL runner can read the same file. Otherwise, add the key on a line of its own.

   ```dotenv
   SPARTACUS_API_KEY=your-key-here
   ```

   The experiment launcher loads `.env` automatically. Check that Git prints `.env` and that Python can start the runner.

   ```bash
   git check-ignore -- .env
   python3 -m assignment2.experiment --help
   ```

## Run the four configurations

Run the first two `hosts` tasks in all four configurations as a pilot. The command resumes the existing WSL pilot when its manifest matches.

```bash
python3 -m assignment2.experiment --output-dir runs/pilot_linux --datasets hosts --task-limit 2
```

Run this command for the full evaluation.

```bash
python3 -m assignment2.experiment --output-dir runs/experiment_linux
```

The default evaluation uses **tickets, citations, hosts, configs, code, threads, revisions, and logs**. Each configuration receives the same incoming tasks in dataset sequence, the same task prompt and public files, and `gemini-3.5-flash-lite` with the same Spartacus defaults. Each agent task has a fresh working directory. Task reuse starts from verified history for each dataset and configuration. Content reuse starts fresh for each trajectory.

| Configuration | `--configs` value | Task reuse | Content reuse |
|---|---|---|---|
| Baseline | `baseline` | Off | Off |
| Task-level reuse only | `task-only` | On | Off |
| Content-level reuse only | `content-only` | Off | On |
| Combined reuse | `combined` | On | On |

To run one configuration at a time, use one of these commands. Each configuration can use the same output directory. Run one process per output directory.

```bash
python3 -m assignment2.experiment --output-dir runs/experiment_linux --configs baseline
python3 -m assignment2.experiment --output-dir runs/experiment_linux --configs task-only
python3 -m assignment2.experiment --output-dir runs/experiment_linux --configs content-only
python3 -m assignment2.experiment --output-dir runs/experiment_linux --configs combined
```

To test the effect of content similarity, run the same task selection with a different `--content-threshold` in a separate directory. The defaults are `0.8` for task lookup and `0.7` for content lookup.

## Resume after an interruption or quota limit

Rerun the same command against the same output directory. Resuming is automatic. Each completed task keeps its original verdict and measurements, including failures. An interrupted task remains pending, and the runner restores previously verified agent answers to its task index where needed. The manifest checks the task selection, inputs, model, thresholds, and implementation before resuming.

The manifest also records absolute dataset paths. Use the same WSL checkout path when resuming. A run created in PowerShell has Windows paths in its manifest, so use a fresh output directory for its WSL equivalent.

To wait and retry automatically after HTTP 429, specify the maximum number of extra attempts per task and the wait between attempts. This example waits two minutes and retries up to twice.

```bash
python3 -m assignment2.experiment --output-dir runs/experiment_linux --quota-retries 2 --quota-wait-seconds 120
```

Use a wait that fits your project's quota. A daily quota may require pausing the run until the quota resets. [Gemini active rate limits](https://aistudio.google.com/rate-limit)

## Use the output in the report

| Output in the run directory | What it contains |
|---|---|
| `manifest.json` | Model, prompt, thresholds, selected task IDs, and input and implementation fingerprints |
| `<dataset>/<configuration>/<tid>/answer.json` | Final answer evaluated by that dataset's verifier |
| `tasks.csv` | Per-task verdict, reuse source and similarity, tool calls, model requests, provider-reported input tokens, elapsed time, and reuse overhead |
| `summary.csv` | Totals by dataset and configuration, plus an `ALL` row for each configuration and comparisons with baseline |
| `summary.md` | Comparison table for the report |
| `interruptions.csv` | Partial measurements for attempts interrupted by Gemini HTTP 429 |

Regenerate the tables without calling the model by rerunning the experiment command with `--reports-only`. Use the original output directory, dataset selection, task limit, thresholds, and model. For the WSL pilot, run the following command.

```bash
python3 -m assignment2.experiment --output-dir runs/pilot_linux --datasets hosts --task-limit 2 --reports-only
```

Accuracy is verifier passes divided by completed tasks. Use rows where `tasks_completed` equals `tasks_expected` for final comparisons. The CSV reports tool-call, model-request, input-token, and time savings against the matching baseline, plus the change in accuracy in percentage points. Positive savings mean a reduction from baseline.

Tool calls count attempted calls, including failed or blocked calls. Model requests count logical provider calls, including subagent calls and context summaries. Transport retries occur within a logical request. Input tokens use the provider's reported usage. `requests_missing_input_usage` identifies requests without usage data, and the corresponding token savings percentage is left blank.

`completion_seconds` includes the first history-index build and the elapsed time of completed tasks. Task time includes staging, lookup, content processing, model execution, verification, and writing the answer. Separate columns break out index build, lookup, index updates, and content processing. `total_active_seconds` also includes recorded HTTP 429 attempts and resume setup. Quota waits and time between invocations are excluded.

For the report, use the `ALL` rows to compare overall accuracy and efficiency. Use the per-dataset rows to show where the optimizations saved tokens or time and where their overhead outweighed the savings.
