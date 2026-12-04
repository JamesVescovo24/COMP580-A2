COMP 480/580 Assignment 2 - Report figures and verification

COPY THE SCRIPTS
Place generate_graphs.py and verify_experiment.py in the Assignment2_COMP_580
repository root. Keep the supplied Spartacus checkout next to the assignment.
The existing experiment_sample run must contain manifest.json, tasks.csv,
summary.csv, run.json state files, and the per-task answer/metrics checkpoints.

OFFLINE REPRODUCIBILITY AUDIT
From the assignment root in Linux/WSL (Python 3.13):
  python3 verify_experiment.py --run-dir runs/experiment_sample
No API requests or source edits. The audit independently grades saved answers
using provided verifiers, checks manifest fingerprints and metrics, then
regenerates the reports in a temporary copy. It permits only relocation of
absolute dataset paths in that copy. Original experiment files are untouched.

REGENERATE FIGURES
Install Matplotlib in your Python environment if needed (tested with 3.10.8):
  python3 -m pip install matplotlib==3.10.8
  python3 generate_graphs.py --run-dir runs/experiment_sample --output-dir report_figures
Five PNGs (300 dpi), five vector PDFs and threshold_replay.csv are produced.
No API requests are made. The scripts use the supplied assignment code and
saved results; the plot script does not hard-code experiment results.

FIGURE DEFINITIONS
01: Total input tokens vs. deterministic verifier accuracy.
02: Offline task-policy threshold replay, not fresh model experiments.
    Raw LSH candidate task counts are computed before canonical-key and
    ambiguity checks. Actual policy decisions are checked using the same
    evolving history index and previously saved verified task-only fallback
    answers. All accepted reuses have identical canonical keys/signatures;
    the accepted and verified curves overlap. The content threshold is not
    varied. No hidden labels are used to decide reuse; provided verifiers
    evaluate already-selected answers. No end-to-end token, runtime or model
    accuracy effects at alternate thresholds are claimed.
03: Per-dataset input-token reduction relative to its matching baseline.
    Negative values indicate more tokens used than baseline.
04: MinHash overhead (initial history index build + task lookup + index update
    + content processing) vs. net recorded completion-time savings. The two
    panels use separate scales; negative savings indicate a slowdown.
05: Agent invocations, tool calls and model requests relative to baseline;
    bar labels show actual completed-task counts.

Completed-task measurements exclude failed API attempts and quota waits.
Completion time includes initial history-index construction but not resume
setup. Interrupted attempts are recorded separately in interruptions.csv.
These plots describe a single run, not statistically estimated causal effects.

FRESH EXPERIMENT REPRODUCTION (requires API credentials/quota)
  python3 -m assignment2.experiment --output-dir runs/experiment_reproduction \
    --datasets tickets citations hosts configs code threads revisions logs \
    --configs baseline task-only content-only combined --task-limit 5 \
    --model gemini-3.5-flash-lite --task-threshold 0.8 --content-threshold 0.7 \
    --quota-retries 2 --quota-wait-seconds 120
Use a fresh output directory to avoid overwriting the historical sample.
Retry options are recommended operational settings, not recorded in manifest.
Live LLM outputs and times need not match exactly. For a byte-for-byte manifest
match, preserve source/data bytes (including line endings) and the sibling
Spartacus checkout. Existing run manifests also record absolute paths.
