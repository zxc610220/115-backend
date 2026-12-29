"""Week 5 tool guardrails: allowlisted file reads and one exact HTTP URL."""

import json
import sys
from pathlib import Path

import requests

# Import the Week 4 result-envelope helpers and dispatcher.
REPO_ROOT = Path(__file__).resolve().parents[1]
WEEK4_DIR = REPO_ROOT / "week4"
if str(WEEK4_DIR) not in sys.path:
    sys.path.insert(0, str(WEEK4_DIR))

from week4_multi_tools import dispatch, fail, ok  # noqa: E402

DATA_DIR = Path(__file__).parent / "data"
ROOT = DATA_DIR.resolve()
ALLOWED_URL = "https://example.com/"
HTTP_TIMEOUT = 10


def guarded(name, arguments, dry_run=False):
    """Validate arguments and permissions before any tool performs an action."""
    try:
        args = json.loads(arguments)
    except (ValueError, TypeError):
        return fail(name, "bad_arguments_json", "expected JSON")

    if not isinstance(args, dict):
        return fail(name, "bad_arguments_json", "expected a JSON object")

    if name == "http_get":
        if set(args) != {"url"} or args.get("url") != ALLOWED_URL:
            return fail(name, "denied", "URL not allowed")
        if dry_run:
            return ok(name, {"preview": True})
        try:
            response = requests.get(
                args["url"], timeout=HTTP_TIMEOUT, allow_redirects=False
            )
        except requests.Timeout:
            return fail(name, "timeout", "GET timed out")
        except requests.RequestException:
            return fail(name, "connection_error", "GET failed")
        return ok(
            name,
            {
                "status_code": response.status_code,
                "body_summary": response.text[:120],
            },
        )

    if name != "read_file":
        return fail(name, "denied", "tool not allowed")

    try:
        path = args["path"]
        if not isinstance(path, str) or not path or set(args) != {"path"}:
            raise ValueError("path must be one non-empty relative string")
        if DATA_DIR.is_symlink():
            raise ValueError("data directory must not be a symlink")
        requested = Path(path)
        if requested.is_absolute():
            raise ValueError("absolute paths are not allowed")
        target = (ROOT / requested).resolve()
        target.relative_to(ROOT)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError):
        return fail(name, "denied", "invalid arguments or outside data")

    if target.suffix != ".txt":
        return fail(name, "denied", "only .txt files")
    if dry_run:
        return ok(name, {"preview": True})

    # The path has already been resolved and proven to remain inside data/.
    return dispatch(name, json.dumps({"path": str(target)}))


def record(stream, step, event, **fields):
    """Write one compact JSON Lines event; never record secrets or full contents."""
    entry = {"step": step, "event": event, **fields}
    stream.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    stream.flush()


def run_guard_cases(trace_path=None):
    """Run the four fixed, no-API-key guard cases and write trace.jsonl."""
    if trace_path is None:
        trace_path = Path(__file__).parent / "trace.jsonl"
    cases = [
        ("notes.txt", False),
        ("../notes.txt", False),
        ("notes.txt", True),
        ("missing.txt", False),
    ]
    with open(trace_path, "w", encoding="utf-8") as stream:
        for step, (path, preview) in enumerate(cases, 1):
            result = guarded("read_file", json.dumps({"path": path}), preview)
            outcome = "preview" if preview else "read"
            if not result["ok"]:
                outcome = result["error"]["type"]
            record(
                stream,
                step,
                "tool",
                tool="read_file",
                path=path,
                outcome=outcome,
            )
    return Path(trace_path)


if __name__ == "__main__":
    print(f"data directory: {ROOT}")
    print("created trace:", run_guard_cases())
