"""Reuse verified answers for equivalent tasks in one assignment dataset.

Run the incoming tasks in sequence with
    python -m assignment2.policy assignment2/datasets/tickets --output-dir runs/tickets
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any

from .datasets import common
from .minhash import LSHIndex, minhash_signature


DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TASK_THRESHOLD = 0.8
TASK_PROMPT = "Read INSTRUCTIONS.md and task.json, then solve the task and write answer.json."
_METADATA = {"tid", "seq", "opened", "reported", "received", "filed"}
_MEMO_ID = re.compile(r"\b(?:CHG|INC|POL)-\d{3,4}\b|\bREL-\d+\.\d+\b", re.I)
_MEMO_STATUS = {
    "CHG": {
        "change-request": r"request\w*|pending",
        "change-approved": r"approv\w*|authoris\w*|authoriz\w*",
        "change-rejected": r"reject\w*|declin\w*",
    },
    "INC": {
        "incident-open": r"ongoing|under investigation",
        "incident-resolved": r"resolv\w*|closed",
    },
    "POL": {
        "policy-draft": r"draft\w*|for comment",
        "policy-final": r"effective|in force",
    },
    "REL": {"release-notes": r"(?!)"},
}
_MEMO_NEGATION = re.compile(r"\b(?:not|never|no longer)\b(?: \w+){0,3} $")

JSONObject = dict[str, Any]


@dataclass(frozen=True)
class ReuseMatch:
    source_id: str
    similarity: float
    answer: JSONObject


@dataclass(frozen=True)
class TaskResult:
    answer: JSONObject | None
    passed: bool
    match: ReuseMatch | None
    task_lookup_seconds: float = 0.0
    task_index_update_seconds: float = 0.0


class GeminiRateLimitError(RuntimeError):
    """Gemini rejected the request with HTTP 429 after Spartacus retried."""


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, allow_nan=False)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_answer(path: Path) -> JSONObject | None:
    try:
        answer = _load_json(path)
    except (FileNotFoundError, ValueError):
        return None
    return answer if isinstance(answer, dict) else None


def _task_id(task: JSONObject) -> str:
    task_id = task["tid"]
    if not isinstance(task_id, str) or not re.fullmatch(r"T-[a-zA-Z0-9_-]+", task_id):
        raise ValueError(f"Invalid task ID {task_id!r}")
    return task_id


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonempty text in task record")
    return " ".join(value.split())


def _memo_key(title: str, body: str, verified_category: str | None) -> tuple[str, str]:
    identifiers = {value.upper() for value in _MEMO_ID.findall(title)}
    if len(identifiers) != 1:
        raise ValueError("Expected one memo identifier")
    identifier = identifiers.pop()
    family = identifier.split("-", 1)[0]
    if verified_category in _MEMO_STATUS[family]:
        return identifier, verified_category

    story = common.norm_text(body)
    statuses = set()
    for categories in _MEMO_STATUS.values():
        for category, pattern in categories.items():
            for match in re.finditer(rf"\b(?:{pattern})\b", story):
                if _MEMO_NEGATION.search(story[:match.start()]):
                    raise ValueError("Negated memo status")
                statuses.add(category)
    if family == "REL" and not statuses:
        return identifier, "release-notes"
    if len(statuses) == 1 and statuses <= _MEMO_STATUS[family].keys():
        return identifier, statuses.pop()
    raise ValueError("Ambiguous memo status")


def _citation_key(citation: JSONObject, venue_aliases: dict[str, str]) -> JSONObject:
    authors = citation["authors"]
    if not isinstance(authors, list) or type(citation["year"]) is not int:
        raise ValueError("Invalid citation metadata")
    author_names = [_text(author) for author in authors]
    abbreviated = bool(author_names and common.norm_text(author_names[-1]) == "et al")
    if abbreviated:
        author_names.pop()
    normalized = {key: value for key, value in citation.items() if key != "pages"}
    venue = common.norm_text(_text(citation["venue"]))
    normalized.update(
        doi=common.norm_doi(citation.get("doi")),
        title=common.norm_title(_text(citation["title"])),
        venue=venue_aliases.get(venue, venue),
        authors=(abbreviated, [common.norm_author(name) for name in author_names]),
    )
    return normalized


def _task_key(
    task: JSONObject, venue_aliases: dict[str, str], verified_category: str | None = None
) -> str | None:
    fields = {key: value for key, value in task.items() if key not in _METADATA}
    try:
        if "scenario" in fields:
            scenario = _text(fields["scenario"])
            if not re.fullmatch(r"[a-zA-Z]+-?\d+", scenario):
                return None
            fields["scenario"] = common.norm_code(scenario)
            fields["kind"] = _text(fields["kind"]).casefold()
            if fields["target"] is not None:
                fields["target"] = _text(fields["target"]).casefold()
            fields.pop("subject", None)
            fields.pop("body", None)
        elif "citation" in fields:
            fields["citation"] = _citation_key(fields["citation"], venue_aliases)
            fields.pop("raw", None)
        elif "product" in fields:
            fields["product"] = _text(fields["product"]).casefold()
            fields["error_code"] = common.norm_code(_text(fields["error_code"]))
            fields["platform"] = _text(fields["platform"]).casefold()
            fields["subject"] = _text(fields["subject"]).casefold()
            fields["body"] = _text(fields["body"])
        elif "exception" in fields:
            fields["exception"] = _text(fields["exception"]).rsplit(".", 1)[-1].casefold()
            fields["top_frame"] = common.norm_frame(_text(fields["top_frame"]))
            fields["version"] = common.norm_version(_text(fields["version"]))
            fields["title"] = _text(fields["title"]).casefold()
            fields["body"] = _text(fields["body"])
            fields["stacktrace"] = _text(fields["stacktrace"])
        else:
            fields["title"], fields["body"] = _memo_key(
                _text(fields["title"]), _text(fields["body"]), verified_category
            )
        return _json(fields)
    except (KeyError, TypeError, ValueError):
        return None


def _history_answer(record: JSONObject) -> JSONObject:
    for field in ("answer", "verdict"):
        if field in record:
            return record.pop(field)
    if "exception" in record:
        fields = ("component", "root_cause")
    elif "product" in record:
        fields = ("resolution_id",)
    else:
        fields = ("category",)
    return {field: record.pop(field) for field in fields}


def run_spartacus(
    workdir: Path, *, model: str = DEFAULT_MODEL, content_reuse: bool = False,
    content_threshold: float | None = None, metrics_path: Path | None = None,
) -> None:
    """Run the provided harness on a staged task directory."""
    checkout = Path(__file__).resolve().parents[2] / "Spartacus"
    module = "spartacus"
    cwd = checkout if (checkout / "spartacus" / "__main__.py").is_file() else None
    options = []
    if content_reuse or metrics_path is not None:
        module = "assignment2.content"
        cwd = Path(__file__).resolve().parents[1]
        if not content_reuse:
            options.append("--no-content-reuse")
        if content_threshold is not None:
            options.extend(("--content-threshold", str(content_threshold)))
        if metrics_path is not None:
            options.extend(("--metrics-path", str(metrics_path.resolve())))
    result = subprocess.run(
        [sys.executable, "-B", "-m", module, "-m", model,
         "-d", str(workdir.resolve()), "-p", TASK_PROMPT, *options],
        cwd=cwd,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode and "RuntimeError: HTTP 429 from generativelanguage.googleapis.com:" in result.stderr:
        raise GeminiRateLimitError(f"Gemini rate limit reached for {model} (HTTP 429).")
    if result.stderr:
        sys.stderr.write(result.stderr)
    result.check_returncode()


class TaskReusePolicy:
    """Keep a verified history and learn from successful runs in this instance."""

    def __init__(
        self, dataset_dir: str | Path, *, threshold: float = DEFAULT_TASK_THRESHOLD, enabled: bool = True
    ) -> None:
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        self.dataset_dir = Path(dataset_dir).resolve()
        self._env = self.dataset_dir / "env"
        self._threshold = threshold
        self._enabled = enabled
        self._index = LSHIndex()
        self._entries: list[tuple[str, str, JSONObject]] = []
        self._venue_aliases: dict[str, str] = {}
        if not enabled:
            return
        db_path = self._env / "db.json"
        if db_path.is_file():
            for venue in _load_json(db_path)["venues"]:
                for alias in (venue["name"], *venue["abbrev"]):
                    self._venue_aliases[common.norm_text(alias)] = venue["abbrev"][0]

        first_memo_ids: dict[str, str] = {}
        for record in common.load_jsonl(self._env / "history.jsonl"):
            history_id = record.pop("hid")
            answer = _history_answer(record)
            if not isinstance(answer, dict):
                raise ValueError(f"Invalid verified answer for {history_id}")
            category = answer.get("category")
            key = _task_key(record, self._venue_aliases, verified_category=category)
            if key is not None:
                if category is not None:
                    answer["duplicate_of"] = first_memo_ids.setdefault(key, history_id)
                self._remember(history_id, key, answer)

    def _remember(self, source_id: str, key: str, answer: JSONObject) -> None:
        stored = deepcopy(answer)
        self._index.add(str(len(self._entries)), minhash_signature(f"assignment task {key}"))
        self._entries.append((source_id, key, stored))

    def lookup(self, task: JSONObject) -> ReuseMatch | None:
        """Return a verified answer when LSH finds an unambiguous equivalent task."""
        if not self._enabled:
            return None
        key = _task_key(task, self._venue_aliases)
        if key is None:
            return None
        signature = minhash_signature(f"assignment task {key}")
        match = None
        for candidate, score in self._index.query(signature, threshold=self._threshold):
            source_id, candidate_key, answer = self._entries[int(candidate)]
            if candidate_key != key:
                continue
            if match is None:
                match = ReuseMatch(source_id, score, deepcopy(answer))
            elif _json(match.answer) != _json(answer):
                return None
        return match

    def _stage_task(self, workdir: Path, task: JSONObject) -> None:
        for name in ("INSTRUCTIONS.md", "history.jsonl", "db.json"):
            source = self._env / name
            if name != "db.json" or source.is_file():
                shutil.copy2(source, workdir / name)
        if "scenario" in task:
            scenario = common.norm_code(_text(task["scenario"]))
            folders = [folder for folder in (self._env / "scenarios").iterdir()
                       if folder.is_dir() and common.norm_code(folder.name) == scenario]
            if len(folders) != 1:
                raise ValueError(f"Expected one directory for scenario {task['scenario']!r}")
            shutil.copytree(folders[0], workdir, dirs_exist_ok=True)
        common.dump_json(task, workdir / "task.json")

    def _verify_answer(self, task_id: str, answer_path: Path) -> bool:
        grade = subprocess.run(
            [sys.executable, "-B", str(self.dataset_dir / "verify.py"),
             "--tid", task_id, "--answer", str(answer_path)],
            stdout=subprocess.DEVNULL,
        )
        if grade.returncode not in (0, 1):
            grade.check_returncode()
        return grade.returncode == 0

    def _remember_task(self, task: JSONObject, task_id: str, answer: JSONObject) -> None:
        if not self._enabled:
            return
        key = _task_key(task, self._venue_aliases)
        if key is not None:
            self._remember(task_id, key, answer)

    def restore_answer(self, task: JSONObject, answer_path: Path) -> bool:
        """Restore progress if a saved answer still passes verification."""
        task_id = _task_id(task)
        answer = _read_answer(answer_path)
        if answer is None or not self._verify_answer(task_id, answer_path):
            return False
        if self.lookup(task) is None:
            self._remember_task(task, task_id, answer)
        return True

    def run_task(
        self, task: JSONObject, *, run_agent: Callable[[Path], None] = run_spartacus
    ) -> TaskResult:
        """Write and grade one answer, learning only from verified agent runs."""
        task_id = _task_id(task)
        lookup_seconds = 0.0
        match = None
        if self._enabled:
            lookup_started = perf_counter()
            match = self.lookup(task)
            lookup_seconds = perf_counter() - lookup_started
        with TemporaryDirectory(prefix="assignment2-task-") as directory:
            workdir = Path(directory)
            answer_path = workdir / "answer.json"
            if match is not None:
                common.dump_json(match.answer, answer_path)
            else:
                self._stage_task(workdir, task)
                run_agent(workdir)

            answer = _read_answer(answer_path)
            if answer is None:
                return TaskResult(None, False, match, lookup_seconds)
            # The verdict is consumed only after choosing and producing the final answer.
            passed = self._verify_answer(task_id, answer_path)
        index_seconds = 0.0
        if self._enabled and match is None and passed:
            index_started = perf_counter()
            self._remember_task(task, task_id, answer)
            index_seconds = perf_counter() - index_started
        return TaskResult(answer, passed, match, lookup_seconds, index_seconds)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dataset", type=Path, help="Directory containing env and verify.py")
    parser.add_argument("--output-dir", required=True, type=Path, help="Where to write task answers")
    parser.add_argument("--tid", help="Run just this task ID")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Spartacus model on cache misses")
    parser.add_argument("--resume", action="store_true", help="Skip previously verified answers in the output directory")
    parser.add_argument("--content-reuse", action="store_true", help="Fold similar tool outputs within each run")
    parser.add_argument("--no-task-reuse", action="store_true", help="Run the agent for every task")
    args = parser.parse_args(argv)
    dataset = args.dataset.resolve()
    output_dir = args.output_dir.resolve()
    if output_dir.is_relative_to(dataset):
        parser.error("--output-dir must be outside the dataset directory")

    incoming = dataset / "env" / "incoming"
    tasks = [_load_json(path) for path in incoming.glob("*.json")]
    tasks = [task for task in tasks if args.tid is None or task["tid"] == args.tid]
    if not tasks:
        parser.error("No matching incoming tasks")

    policy = TaskReusePolicy(dataset, enabled=not args.no_task_reuse)
    run_agent = partial(run_spartacus, model=args.model)
    if args.content_reuse:
        run_agent = partial(run_agent, content_reuse=True)
    all_passed = True
    for task in sorted(tasks, key=lambda item: (item.get("seq", 0), item["tid"])):
        task_id = _task_id(task)
        answer_path = output_dir / task_id / "answer.json"
        if args.resume and policy.restore_answer(task, answer_path):
            print(json.dumps({"tid": task_id, "passed": True, "resumed": True}))
            continue
        try:
            result = policy.run_task(task, run_agent=run_agent)
        except GeminiRateLimitError as error:
            print(f"{task_id}: {error} Rerun with --resume when quota is available.", file=sys.stderr)
            return 1
        common.dump_json(result.answer, answer_path)
        print(json.dumps({"tid": task_id, "passed": result.passed,
                          "reused_from": result.match.source_id if result.match else None,
                          "similarity": result.match.similarity if result.match else None}))
        all_passed = all_passed and result.passed
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
