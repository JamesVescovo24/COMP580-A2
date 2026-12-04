COMP 480/580 Assignment 2 - Report figures

See ../../README.md for setup, the saved-run audit, and figure generation.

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
