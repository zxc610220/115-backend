"""Generate a before/after trace for the Week 6 repeat-call feature.

This uses a deterministic stand-in sequence (not a Groq API request).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEEK5_DIR = ROOT / "week5"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(WEEK5_DIR) not in sys.path:
    sys.path.insert(0, str(WEEK5_DIR))

from harness import dispatch_with_repeat_guard  # noqa: E402
from week5_guard import guarded, record  # noqa: E402

TOOL_NAME = "read_file"
ARGUMENTS = '{"path":"notes.txt"}'
TRACE_PATH = Path(__file__).parent / "repeat_guard_comparison.jsonl"


def main():
    with open(TRACE_PATH, "w", encoding="utf-8") as stream:
        # Before: Week 5 guarded dispatch has no duplicate-call memory.
        for step in (1, 2):
            result = guarded(TOOL_NAME, ARGUMENTS)
            record(
                stream,
                step,
                "tool",
                variant="before",
                tool=TOOL_NAME,
                same_arguments=True,
                ok=result["ok"],
                error=result.get("error", {}).get("type"),
            )

        # After: the Week 6 policy remembers identical tool+argument pairs.
        seen = {}
        for step in (1, 2):
            result = dispatch_with_repeat_guard(
                TOOL_NAME, ARGUMENTS, seen, dry_run=False
            )
            record(
                stream,
                step,
                "tool",
                variant="after",
                tool=TOOL_NAME,
                same_arguments=True,
                ok=result["ok"],
                error=result.get("error", {}).get("type"),
            )

    print("created comparison trace:", TRACE_PATH)
    print(TRACE_PATH.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
