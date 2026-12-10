"""Start an evaluation run and wait for its summary.

Usage:
    python scripts/run_eval.py --questions smoke.jsonl
    python scripts/run_eval.py --questions questions.jsonl --limit 50 --version eval-v1
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://localhost:8085"


def call(url: str, payload: dict | None, method: str) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read() or b"{}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", default="smoke.jsonl")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--version", default=None)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()

    started = call(f"{BASE}/v1/runs", {"questions_file": args.questions, "limit": args.limit, "eval_set_version": args.version}, "POST")
    run_id = started["run_id"]
    print(f"run {run_id} started")

    deadline = time.time() + args.timeout
    while time.time() < deadline:
        run = call(f"{BASE}/v1/runs/{run_id}", None, "GET")
        if run.get("status") in ("succeeded", "failed"):
            print(json.dumps(run.get("summary") or {"error": run.get("error")}, indent=2))
            print(f"result {run.get('result_path')}")
            return 0 if run.get("status") == "succeeded" else 1
        progress = run.get("progress") or {}
        print(f"  {progress.get('done')}/{progress.get('total')}", end="\r")
        time.sleep(3)

    print("timed out")
    return 1


if __name__ == "__main__":
    sys.exit(main())
