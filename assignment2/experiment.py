"""Run and resume the four assignment configurations and export report tables."""

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter, sleep

from .content import AgentMetrics, DEFAULT_CONTENT_THRESHOLD
from .policy import (
    DEFAULT_MODEL, DEFAULT_TASK_THRESHOLD, TASK_PROMPT, GeminiRateLimitError,
    TaskReusePolicy, _task_id, run_spartacus,
)


CONFIGURATIONS = {
    "baseline": (False, False),
    "task-only": (True, False),
    "content-only": (False, True),
    "combined": (True, True),
}
DEFAULT_DATASETS = ("tickets", "citations", "hosts", "configs", "code", "threads", "revisions", "logs")
DATASET_NAMES = (*DEFAULT_DATASETS, "bugs", "docs")
DATASET_ROOT = Path(__file__).resolve().parent / "datasets"
AGENT_FIELDS = tuple(asdict(AgentMetrics()))
TASK_FIELDS = (
    "dataset", "configuration", "tid", "sequence", "passed", "agent_invoked",
    "reused_from", "similarity", *AGENT_FIELDS, "elapsed_seconds",
    "task_lookup_seconds", "task_index_update_seconds",
)
SUMMARY_FIELDS = (
    "dataset", "configuration", "tasks_expected", "tasks_completed", "tasks_passed",
    "accuracy_pct", "agent_invocations", "task_reuses", *AGENT_FIELDS,
    "completion_seconds", "history_index_build_seconds", "task_lookup_seconds",
    "task_index_update_seconds", "resume_setup_seconds", "interrupted_attempts",
    "interrupted_seconds", "total_active_seconds", "accuracy_delta_pp", "tool_call_savings_pct",
    "model_request_savings_pct", "input_token_savings_pct", "time_savings_pct",
)


@dataclass(frozen=True)
class Run:
    dataset: Path
    configuration: str
    directory: Path
    tasks: list[dict]

    def answer_path(self, task: dict) -> Path:
        return self.directory / _task_id(task) / "answer.json"

    def checkpoint_path(self, task: dict) -> Path:
        return self.answer_path(task).with_name("metrics.json")


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write_file(path: Path, write) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".writing-", encoding="utf-8",
                            newline="", mode="w", delete=False) as handle:
        temp = Path(handle.name)
        try:
            write(handle)
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _write_json(path: Path, value) -> None:
    def write(handle):
        json.dump(value, handle, indent=2, ensure_ascii=True, allow_nan=False)
        handle.write("\n")
    _write_file(path, write)


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    def write(handle):
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    _write_file(path, write)


def _fingerprint(root: Path, paths) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _load_inputs(dataset_root: Path, names: list[str], limit: int | None) -> dict:
    inputs = {}
    for name in names:
        dataset = dataset_root / name
        env = dataset / "env"
        verify = dataset / "verify.py"
        tasks = [_read_json(path) for path in (env / "incoming").glob("*.json")]
        tasks.sort(key=lambda task: (task.get("seq", 0), _task_id(task)))
        tasks = tasks[:limit]
        if not tasks or not verify.is_file():
            raise ValueError(f"Missing incoming tasks or verifier in {dataset}")
        if len({_task_id(task) for task in tasks}) != len(tasks):
            raise ValueError(f"Duplicate task ID in {dataset}")
        inputs[name] = (dataset, tasks)
    return inputs


def _manifest(args, inputs: dict) -> dict:
    source = Path(__file__).resolve().parent
    harness = source.parents[1] / "Spartacus" / "spartacus"
    return {
        "model": args.model,
        "prompt": TASK_PROMPT,
        "task_threshold": args.task_threshold,
        "content_threshold": args.content_threshold,
        "configurations": {key: list(flags) for key, flags in CONFIGURATIONS.items()},
        "implementation_sha256": _fingerprint(source, (source / name for name in (
            "minhash.py", "policy.py", "content.py", "experiment.py",
        ))),
        "harness_sha256": _fingerprint(harness, harness.glob("*.py")) if harness.is_dir() else None,
        "datasets": {
            name: {
                "path": str(dataset),
                "task_ids": [_task_id(task) for task in tasks],
                "public_inputs_sha256": _fingerprint(dataset, [dataset / "verify.py", *(
                    path for path in (dataset / "env").rglob("*") if path.is_file()
                )]),
            }
            for name, (dataset, tasks) in inputs.items()
        },
    }


def _agent_metrics(path: Path) -> dict:
    return asdict(AgentMetrics(**_read_json(path)))


def _attempt(run: Run, task: dict, policy: TaskReusePolicy, args, state: dict, state_path: Path):
    _, content_reuse = CONFIGURATIONS[run.configuration]
    task_id = _task_id(task)
    for attempt in range(args.quota_retries + 1):
        started = perf_counter()
        with TemporaryDirectory(prefix="assignment2-metrics-") as directory:
            metrics_path = Path(directory) / "agent.json"

            def run_agent(workdir):
                run_spartacus(workdir, model=args.model, content_reuse=content_reuse,
                              content_threshold=args.content_threshold, metrics_path=metrics_path)

            try:
                result = policy.run_task(task, run_agent=run_agent)
            except GeminiRateLimitError as error:
                state["interruptions"].append({
                    "dataset": run.dataset.name, "configuration": run.configuration, "tid": task_id,
                    "reason": "http_429", "elapsed_seconds": perf_counter() - started,
                    **_agent_metrics(metrics_path),
                })
                _write_json(state_path, state)
                message = f"{run.dataset.name}/{run.configuration}/{task_id}. {error}"
                if attempt == args.quota_retries:
                    raise GeminiRateLimitError(message) from None
                print(f"{message} Retrying in {args.quota_wait_seconds:g} seconds.", file=sys.stderr)
                sleep(args.quota_wait_seconds)
                continue

            invoked = result.match is None
            metrics = _agent_metrics(metrics_path) if invoked else asdict(AgentMetrics())
            answer_path = run.answer_path(task)
            _write_json(answer_path, result.answer)
            row = {
                "dataset": run.dataset.name, "configuration": run.configuration, "tid": task_id,
                "sequence": task.get("seq", 0), "passed": result.passed, "agent_invoked": invoked,
                "reused_from": None if invoked else result.match.source_id,
                "similarity": None if invoked else result.match.similarity,
                **metrics, "elapsed_seconds": perf_counter() - started,
                "task_lookup_seconds": result.task_lookup_seconds,
                "task_index_update_seconds": result.task_index_update_seconds,
            }
            _write_json(run.checkpoint_path(task), row)
            print(json.dumps(row), flush=True)
            return


def _run(run: Run, args) -> None:
    checkpoints = [(task, run.checkpoint_path(task)) for task in run.tasks]
    if all(path.is_file() for _, path in checkpoints):
        return

    task_reuse, _ = CONFIGURATIONS[run.configuration]
    started = perf_counter()
    policy = TaskReusePolicy(run.dataset, threshold=args.task_threshold, enabled=task_reuse)
    index_seconds = perf_counter() - started if task_reuse else 0.0
    state_path = run.directory / "run.json"
    restoring = state_path.is_file()
    state = _read_json(state_path) if restoring else {
        "history_index_build_seconds": index_seconds, "resume_setup_seconds": 0.0, "interruptions": [],
    }
    if restoring and task_reuse:
        state["resume_setup_seconds"] += index_seconds
    _write_json(state_path, state)

    for task, path in checkpoints:
        if path.is_file():
            row = _read_json(path)
            if task_reuse and row["passed"] and row["agent_invoked"]:
                started = perf_counter()
                if not policy.restore_answer(task, run.answer_path(task)):
                    raise ValueError(f"Checkpoint answer failed re-verification in {path.parent}")
                state["resume_setup_seconds"] += perf_counter() - started
                _write_json(state_path, state)
        else:
            print(f"Running {run.dataset.name}/{run.configuration}/{_task_id(task)}", file=sys.stderr)
            _attempt(run, task, policy, args, state, state_path)


def _summarize(dataset: str, config: str, expected: int, rows: list[dict], states: list[dict]) -> dict:
    passed = sum(row["passed"] for row in rows)
    initial_seconds = sum(state.get("history_index_build_seconds", 0.0) for state in states)
    interruptions = [attempt for state in states for attempt in state.get("interruptions", [])]
    completion_seconds = initial_seconds + sum(row["elapsed_seconds"] for row in rows)
    resume_seconds = sum(state.get("resume_setup_seconds", 0.0) for state in states)
    interrupted_seconds = sum(attempt["elapsed_seconds"] for attempt in interruptions)
    return {
        "dataset": dataset, "configuration": config, "tasks_expected": expected,
        "tasks_completed": len(rows), "tasks_passed": passed,
        "accuracy_pct": passed * 100 / len(rows) if rows else None,
        "agent_invocations": sum(row["agent_invoked"] for row in rows),
        "task_reuses": sum(not row["agent_invoked"] for row in rows),
        **{field: sum(row[field] for row in rows) for field in AGENT_FIELDS},
        "completion_seconds": completion_seconds,
        "history_index_build_seconds": initial_seconds,
        "task_lookup_seconds": sum(row["task_lookup_seconds"] for row in rows),
        "task_index_update_seconds": sum(row["task_index_update_seconds"] for row in rows),
        "resume_setup_seconds": resume_seconds,
        "interrupted_attempts": len(interruptions),
        "interrupted_seconds": interrupted_seconds,
        "total_active_seconds": completion_seconds + resume_seconds + interrupted_seconds,
    }


def _number(value) -> str:
    return "—" if value is None else f"{value:,.2f}"


def _reports(output: Path, runs: list[Run]) -> None:
    all_rows, summaries, interruptions = [], [], []
    config_runs = {config: [] for config in CONFIGURATIONS}
    for run in runs:
        paths = (run.checkpoint_path(task) for task in run.tasks)
        rows = [_read_json(path) for path in paths if path.is_file()]
        state_path = run.directory / "run.json"
        state = _read_json(state_path) if state_path.is_file() else {}
        all_rows.extend(rows)
        interruptions.extend(state.get("interruptions", []))
        summaries.append(_summarize(run.dataset.name, run.configuration, len(run.tasks), rows, [state]))
        config_runs[run.configuration].append((len(run.tasks), rows, state))
    for config, groups in config_runs.items():
        summaries.append(_summarize("ALL", config, sum(count for count, _, _ in groups),
                                    [row for _, rows, _ in groups for row in rows],
                                    [state for _, _, state in groups]))

    baselines = {row["dataset"]: row for row in summaries if row["configuration"] == "baseline"}
    for row in summaries:
        base = baselines[row["dataset"]]
        if (row["tasks_completed"] != row["tasks_expected"]
                or base["tasks_completed"] != base["tasks_expected"]):
            continue
        row["accuracy_delta_pp"] = row["accuracy_pct"] - base["accuracy_pct"]
        for field, savings in (("tool_calls", "tool_call_savings_pct"),
                               ("model_requests", "model_request_savings_pct"),
                               ("input_tokens", "input_token_savings_pct"),
                               ("completion_seconds", "time_savings_pct")):
            if field == "input_tokens" and (base["requests_missing_input_usage"]
                                            or row["requests_missing_input_usage"]):
                continue
            if base[field]:
                row[savings] = 100 * (base[field] - row[field]) / base[field]

    _write_csv(output / "tasks.csv", TASK_FIELDS, all_rows)
    _write_csv(output / "summary.csv", SUMMARY_FIELDS, summaries)
    _write_csv(output / "interruptions.csv", ("dataset", "configuration", "tid", "reason",
                                             "elapsed_seconds", *AGENT_FIELDS), interruptions)

    def write_table(handle):
        handle.write("# Experiment results\n\n"
                     "Accuracy uses completed tasks. Baseline comparisons appear after both runs finish.\n"
                     "Token totals use provider-reported input usage. See `summary.csv` for missing usage "
                     "and `interruptions.csv` for interrupted attempts.\n\n"
                     "| Dataset | Configuration | Completed | Accuracy % | Tool calls | Model requests | "
                     "Input tokens | Completion s | Reuse overhead s | Token savings % | Time savings % |\n"
                     "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n")
        for row in summaries:
            overhead = sum(row[key] for key in ("history_index_build_seconds", "task_lookup_seconds",
                                               "task_index_update_seconds", "content_processing_seconds"))
            cells = (row["dataset"], row["configuration"], f"{row['tasks_completed']}/{row['tasks_expected']}",
                     _number(row["accuracy_pct"]), str(row["tool_calls"]), str(row["model_requests"]),
                     str(row["input_tokens"]), _number(row["completion_seconds"]), _number(overhead),
                     _number(row.get("input_token_savings_pct")), _number(row.get("time_savings_pct")))
            handle.write("| " + " | ".join(cells) + " |\n")
    _write_file(output / "summary.md", write_table)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, default=DATASET_ROOT)
    parser.add_argument("--datasets", nargs="+", choices=DATASET_NAMES, default=list(DEFAULT_DATASETS))
    parser.add_argument("--configs", nargs="+", choices=CONFIGURATIONS, default=list(CONFIGURATIONS))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--task-limit", type=int, help="Use the first N tasks per dataset for a pilot run")
    parser.add_argument("--task-threshold", type=float, default=DEFAULT_TASK_THRESHOLD)
    parser.add_argument("--content-threshold", type=float, default=DEFAULT_CONTENT_THRESHOLD)
    parser.add_argument("--quota-retries", type=int, default=0, help="Additional attempts per task after HTTP 429")
    parser.add_argument("--quota-wait-seconds", type=float, default=90)
    parser.add_argument("--reports-only", action="store_true", help="Refresh tables without calling the model")
    args = parser.parse_args(argv)
    if args.task_limit is not None and args.task_limit < 1:
        parser.error("--task-limit must be positive")
    if args.quota_retries < 0 or not 0 <= args.quota_wait_seconds < float("inf"):
        parser.error("Retry count and wait must be finite and nonnegative")
    if not (0 <= args.task_threshold <= 1 and 0 <= args.content_threshold <= 1):
        parser.error("Similarity thresholds must be between 0 and 1")

    output = args.output_dir.resolve()
    dataset_root = args.dataset_root.resolve()
    if output.is_relative_to(dataset_root):
        parser.error("--output-dir must be outside the dataset root")
    try:
        inputs = _load_inputs(dataset_root, list(dict.fromkeys(args.datasets)), args.task_limit)
        manifest = _manifest(args, inputs)
        manifest_path = output / "manifest.json"
        if manifest_path.is_file():
            if _read_json(manifest_path) != manifest:
                parser.error("Experiment settings or inputs changed. Use the original settings or a new output directory.")
        elif args.reports_only:
            parser.error("--reports-only requires an existing experiment manifest")
        else:
            if output.is_dir() and any(output.iterdir()):
                parser.error("Existing output has no experiment manifest. Use a new output directory.")
            _write_json(manifest_path, manifest)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    runs = [Run(dataset, config, output / name / config, tasks)
            for name, (dataset, tasks) in inputs.items() for config in CONFIGURATIONS]
    try:
        if not args.reports_only:
            for run in runs:
                if run.configuration in args.configs:
                    _run(run, args)
    except GeminiRateLimitError as error:
        print(f"{error} Checkpoints saved. Rerun the same command when quota is available.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted. Rerun the same command to continue from the last checkpoint.", file=sys.stderr)
        return 130
    finally:
        _reports(output, runs)
        print(f"Report tables written to {output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
