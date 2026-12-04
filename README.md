# COMP 480/580 Assignment 2: MinHash for Efficient Agent Trajectories

This project compares a Spartacus agent with and without task-level and content-level MinHash reuse. The saved experiment uses `gemini-3.5-flash-lite` on five tasks each from `tickets`, `citations`, `hosts`, `configs`, `code`, `threads`, `revisions`, and `logs`. Each configuration sees the same 40 tasks in the same order.

## Setup

From the repository root, use Linux or Ubuntu on WSL with Python 3.13 or later. The experiment and audit use the standard library. The live agent uses Bash and other Unix command-line tools.

Keep the supplied Spartacus checkout in a sibling directory named `Spartacus`. If you need a fresh copy, run these commands from the assignment repository root.

```bash
git clone https://github.com/sahiljoshi515/Spartacus.git ../Spartacus
git -C ../Spartacus checkout --detach 711db625b3513a34c6521010ea64a35635825b5a
python3 -m assignment2.experiment --help
```

The pinned revision is the harness used in the saved experiment. The assignment checkout itself can have any name.

## Verify the saved results and rebuild the figures

The reported run is stored in [`runs/experiment_sample`](runs/experiment_sample). The audit verifies all 160 saved answers against the dataset verifiers, reconciles the metrics, and regenerates the four report tables in a temporary copy. It checks the archived fingerprints across checkout paths and line endings.

```bash
python3 verify_experiment.py --run-dir runs/experiment_sample
```

For a checkout on a Windows drive, run the saved-run audit in PowerShell with `python` in place of `python3` to avoid slower filesystem access through WSL.

The audit and figure generator require no Gemini key. Install Matplotlib once to rebuild the five figures and the task-threshold replay.

```bash
python3 -m venv ../comp580-a2-venv
../comp580-a2-venv/bin/python -m pip install matplotlib==3.10.8
../comp580-a2-venv/bin/python generate_graphs.py --run-dir runs/experiment_sample --output-dir runs/rebuilt_figures
```

On Ubuntu, install `python3-venv` if Python reports that `ensurepip` is unavailable.

The [saved figures](report_graphs_and_code/report_figures) include PNG and PDF copies. Figure 2 replays task-policy decisions using saved verified fallback answers. It measures how the task threshold affects LSH candidates and accepted reuse.

## Reproduce the live experiment

For live runs, put a Gemini key with quota for `gemini-3.5-flash-lite` in a local `.env` file in the repository root, or set `SPARTACUS_API_KEY` in the current shell. Git ignores `.env`.

```dotenv
SPARTACUS_API_KEY=your-key-here
```

Run a two-task pilot across all four configurations.

```bash
python3 -m assignment2.experiment --output-dir runs/reproduction_pilot --datasets hosts --task-limit 2
```

Run the same evaluation as the saved experiment. Use a fresh output directory.

```bash
python3 -m assignment2.experiment --output-dir runs/reproduction \
  --datasets tickets citations hosts configs code threads revisions logs \
  --configs baseline task-only content-only combined --task-limit 5 \
  --model gemini-3.5-flash-lite --task-threshold 0.8 --content-threshold 0.7 \
  --quota-retries 2 --quota-wait-seconds 120
```

| Configuration | Task reuse | Content reuse |
| --- | --- | --- |
| `baseline` | Off | Off |
| `task-only` | On | Off |
| `content-only` | Off | On |
| `combined` | On | On |

For the full benchmark on all incoming tasks across the same eight datasets, omit `--task-limit` and choose a separate output directory. To run one configuration at a time, pass one value to `--configs` per invocation. Keep the remaining experiment settings and output directory the same, and use one process per output directory.

To resume an interrupted run, rerun the same command from the original checkout path. The runner checks the saved manifest, including absolute dataset paths, and continues from completed checkpoints. After a rename or move, use a fresh output directory for live runs. Use the offline audit above for the archived sample. For runs created in the current checkout, append `--reports-only` to the original command to refresh tables from checkpoints.

Live model responses and runtimes can vary. MinHash signatures are deterministic, and the runner selects tasks in sequence order.

## Read the outputs

| File | Contents |
| --- | --- |
| `manifest.json` | Model, prompt, thresholds, selected tasks, and input and implementation fingerprints |
| `<dataset>/<configuration>/<tid>/answer.json` | Submitted answer for the dataset verifier |
| `tasks.csv` | Verifier verdict, reuse decision, tool calls, model requests, provider-reported input tokens, and timings |
| `summary.csv`, `summary.md` | Per-dataset and aggregate comparisons against baseline |
| `interruptions.csv` | Attempts interrupted by Gemini HTTP 429 |

Completion time includes task work and MinHash overhead. Interrupted attempts are recorded separately. Completion time excludes quota waits. Compare configurations using rows where `tasks_completed` equals `tasks_expected`.

The implementation lives in [`assignment2/minhash.py`](assignment2/minhash.py), [`assignment2/policy.py`](assignment2/policy.py), and [`assignment2/content.py`](assignment2/content.py). The datasets under `assignment2/datasets/` each have their own `env/INSTRUCTIONS.md` and verifier.
