"""Fold tool results into lossless, zero-context diffs within one trajectory."""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from difflib import unified_diff
from itertools import islice
from pathlib import Path
from time import perf_counter

from .datasets.common import content_tokens
from .minhash import LSHIndex, minhash_signature


_READ_TOOLS = {"read_file", "grep", "list_files", "bash"}
_UNSAFE_TEXT = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufffd]")
_TRUNCATED = re.compile(r"(?m)^\.\.\. (?:truncated at |\d+ characters cut|and \d+ more)")
_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DEFAULT_CONTENT_THRESHOLD = 0.7


@dataclass
class AgentMetrics:
    tool_calls: int = 0
    model_requests: int = 0
    input_tokens: int = 0
    requests_missing_input_usage: int = 0
    content_processing_seconds: float = 0.0
    folded_outputs: int = 0
    tool_result_chars_saved: int = 0

    def record_content(self, seconds: float, saved_chars: int) -> None:
        self.content_processing_seconds += seconds
        self.folded_outputs += saved_chars > 0
        self.tool_result_chars_saved += saved_chars


@dataclass(frozen=True)
class _BaseOutput:
    number: int
    tool: str
    path: str | None
    lines: tuple[str, ...]
    numbered: bool


def _split_output(output: str, tool: str) -> tuple[tuple[str, ...], bool]:
    lines = tuple(output.split("\n"))
    # read_file adds presentation line numbers. Diff the file lines so an
    # insertion does not turn every subsequent line into a replacement.
    if tool == "read_file" and all(line.startswith(f"{n}\t") for n, line in enumerate(lines, 1)):
        return tuple(line.split("\t", 1)[1] for line in lines), True
    return lines, False


def _apply_diff(base: tuple[str, ...], diff: str) -> tuple[str, ...] | None:
    """Apply the exact zero-context unified diff sent to the model."""
    patch = diff.split("\n")
    result: list[str] = []
    cursor = 0
    pos = 0
    while pos < len(patch):
        hunk = _HUNK.fullmatch(patch[pos])
        if hunk is None:
            return None
        old_count = int(hunk[2] or 1)
        new_count = int(hunk[4] or 1)
        old_start = int(hunk[1]) - (old_count != 0)
        new_start = int(hunk[3]) - (new_count != 0)
        old_end = old_start + old_count
        if not cursor <= old_start <= old_end <= len(base):
            return None
        result.extend(base[cursor:old_start])

        pos += 1
        removed = patch[pos:pos + old_count]
        added = patch[pos + old_count:pos + old_count + new_count]
        if (len(result) != new_start or removed != ["-" + line for line in base[old_start:old_end]]
                or len(added) != new_count or any(not line.startswith("+") for line in added)):
            return None
        result.extend(line[1:] for line in added)
        cursor = old_end
        pos += old_count + new_count
    result.extend(base[cursor:])
    return tuple(result)


class ContentReuse:
    """Compare text with earlier full results from the current model context."""

    def __init__(
        self, *, threshold: float = DEFAULT_CONTENT_THRESHOLD, preceding_tool_results: int = 0
    ) -> None:
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        self._threshold = threshold
        self._tool_number = preceding_tool_results
        self._indexes = (LSHIndex(bands=32), LSHIndex(bands=32))
        self._bases: dict[str, _BaseOutput] = {}

    def compress(self, output: str, *, tool: str, path: str | None = None) -> str:
        """Return a shorter, reversible representation or the original output."""
        self._tool_number += 1
        if (tool not in _READ_TOOLS or len(output) < 120
                or output.startswith(("ERROR:", "BLOCKED:", "[reuse]"))
                or _UNSAFE_TEXT.search(output) or _TRUNCATED.search(output)):
            return output

        lines, numbered = _split_output(output, tool)
        text = "\n".join(lines)
        tokens = content_tokens(text, mask_numbers=False)
        if len(tokens) < 3:
            return output
        # Masking helps when values vary. Keeping a second signature with numbers
        # preserves distinctions between names such as feature_1 and feature_2.
        signature = minhash_signature(" ".join(tokens))
        masked = content_tokens(text)
        masked_signature = signature if masked == tokens else minhash_signature(" ".join(masked))
        signatures = (signature, masked_signature)
        scores: dict[str, float] = {}
        for index, signature in zip(self._indexes, signatures):
            for key, score in index.query(signature, threshold=self._threshold):
                base = self._bases[key]
                if base.tool == tool and base.numbered == numbered:
                    scores[key] = max(scores.get(key, 0), score)
        candidates = sorted(scores, key=lambda key: (-scores[key], int(key)))
        best = output
        for key in islice(candidates, 8):
            base = self._bases[key]
            source = f"{tool} {json.dumps(base.path, ensure_ascii=False)}" if base.path else tool
            reference = f"[reuse] Base is tool result #{base.number} ({source})."
            patch = ""
            if base.lines == lines:
                candidate = f"{reference} Identical output."
            else:
                diff_lines = list(unified_diff(base.lines, lines, n=0, lineterm=""))[2:]
                patch = "\n".join(diff_lines)
                numbering = " Renumber file lines after applying the diff." if numbered else ""
                candidate = f"{reference} Unlisted lines are unchanged.{numbering}\n{patch}"

            # Use the harness's rough token estimate and leave room for diff markup.
            savings = len(output) - len(candidate)
            if len(candidate) >= len(best) or savings < 48 or savings * 5 < len(output):
                continue
            if base.lines != lines and _apply_diff(base.lines, patch) != lines:
                continue
            best = candidate

        if best == output:
            # Only full results can serve as bases, so references never form chains.
            key = str(self._tool_number)
            for index, signature in zip(self._indexes, signatures):
                index.add(key, signature)
            self._bases[key] = _BaseOutput(self._tool_number, tool, path, lines, numbered)
        return best


def make_content_harness(
    *args, threshold=DEFAULT_CONTENT_THRESHOLD, on_content_processed=None, **kwargs
):
    """Create a Spartacus harness with per-trajectory content reuse."""
    from spartacus import Harness

    class ContentReuseHarness(Harness):
        def _reset_content(self, messages):
            started = perf_counter()
            self._original_results = {}
            self._content = ContentReuse(
                threshold=threshold,
                preceding_tool_results=sum(message["role"] == "tool" for message in messages)
            )
            if on_content_processed is not None:
                on_content_processed(perf_counter() - started, 0)

        def _original_messages(self, messages):
            if not self._original_results:
                return messages
            started = perf_counter()
            originals = [self._original_results.get(id(message), message) for message in messages]
            if on_content_processed is not None:
                on_content_processed(perf_counter() - started, 0)
            return originals

        def run(self, task):
            self._reset_content(self.messages)
            try:
                return super().run(task)
            finally:
                self.messages[:] = self._original_messages(self.messages)
                self._reset_content(self.messages)

        def _event(self, kind, payload):
            # Let Spartacus print and persist the original, then fold the model's copy.
            super()._event(kind, payload)
            if kind == "tool_end":
                started = perf_counter()
                message = self.messages[-1]
                args = payload["call"].get("args")
                path = args.get("path") if isinstance(args, dict) else None
                folded = self._content.compress(
                    message["text"], tool=message["name"], path=path if isinstance(path, str) else None
                )
                if folded != message["text"]:
                    replacement = {**message, "text": folded}
                    self._original_results[id(replacement)] = message
                    self.messages[-1] = replacement
                if on_content_processed is not None:
                    on_content_processed(perf_counter() - started, len(message["text"]) - len(folded))

        def _before_turn(self, messages):
            originals = self._original_messages(messages)
            compacted = super()._before_turn(originals)
            if compacted is originals:
                return messages
            # Compaction sees full outputs and cannot leave dangling references.
            self._reset_content(compacted)
            return compacted

        def _child(self, depth):
            return type(self)(self.workdir, model=self.model, policy=self.policy,
                              on_event=self.on_event, budget_tokens=self.budget_tokens,
                              max_turns=self.max_turns, persist=False, _depth=depth)

    return ContentReuseHarness(*args, **kwargs)


def main(argv: list[str] | None = None) -> int:
    """Run an optionally measured headless Spartacus trajectory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--workdir", required=True)
    parser.add_argument("-m", "--model", required=True)
    parser.add_argument("-p", "--prompt", required=True)
    parser.add_argument("--no-content-reuse", action="store_true")
    parser.add_argument("--content-threshold", type=float, default=DEFAULT_CONTENT_THRESHOLD)
    parser.add_argument("--metrics-path", type=Path)
    args = parser.parse_args(argv)

    checkout = Path(__file__).resolve().parents[2] / "Spartacus"
    if (checkout / "spartacus" / "__main__.py").is_file():
        sys.path.insert(0, str(checkout))
    from spartacus import Harness, config, models, provider
    from spartacus.cli import show_event

    config.load(Path(__file__).resolve().parents[1] / ".env")
    config.load()
    model, _ = models.resolve(args.model)
    metrics = AgentMetrics()
    complete = provider.complete

    def measured_complete(*args, **kwargs):
        # Count at the provider boundary to include subagents and context summaries.
        metrics.model_requests += 1
        metrics.requests_missing_input_usage += 1
        reply = complete(*args, **kwargs)
        input_tokens = (reply.get("usage") or {}).get("input")
        if type(input_tokens) is int and input_tokens > 0:
            metrics.input_tokens += input_tokens
            metrics.requests_missing_input_usage -= 1
        return reply

    def on_event(kind, payload):
        if kind == "tool_start":
            metrics.tool_calls += 1
        show_event(kind, payload)

    event = show_event if args.metrics_path is None else on_event
    if args.no_content_reuse:
        agent = Harness(args.workdir, model=model, on_event=event)
    else:
        agent = make_content_harness(
            args.workdir, model=model, on_event=event, threshold=args.content_threshold,
            on_content_processed=metrics.record_content if args.metrics_path is not None else None,
        )
    if args.metrics_path is not None:
        provider.complete = measured_complete
    try:
        agent.run(args.prompt)
    finally:
        if args.metrics_path is not None:
            provider.complete = complete
            args.metrics_path.write_text(json.dumps(asdict(metrics)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
