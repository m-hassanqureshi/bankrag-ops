"""End to end smoke check for the running stack.

Checks every health endpoint, one retrieval, one answered query and one abstention.
Exit code 0 only when all checks pass. Prints one line per check.

Usage:
    python scripts/smoke_check.py
    python scripts/smoke_check.py --gateway http://localhost:8080
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HEALTH = {
    "gateway": "http://localhost:8080",
    "ingestion": "http://localhost:8081",
    "embedding": "http://localhost:8082",
    "retrieval": "http://localhost:8083",
    "generation": "http://localhost:8084",
    "evaluation": "http://localhost:8085",
    "mockllm": "http://localhost:8090",
}


def get(url: str, timeout: float = 30.0) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, {}


def post(url: str, payload: dict, key: str, timeout: float = 120.0) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    request.add_header("Content-Type", "application/json")
    if key:
        request.add_header("X-API-Key", key)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gateway", default="http://localhost:8080")
    parser.add_argument("--api-key", default=os.environ.get("GATEWAY_API_KEY", ""))
    args = parser.parse_args()

    results: list[tuple[str, bool, str]] = []

    for name, base in HEALTH.items():
        status, body = get(f"{base}/health")
        ok = status == 200 and body.get("status") in ("ok", "degraded")
        results.append((f"health {name}", ok, f"http {status} {body.get('status', '')}"))

    gateway = args.gateway.rstrip("/")

    status, body = post(f"{gateway}/v1/query", {"question": "What length of PIN does a customer create when registering for a Konnect BB Account?"}, args.api_key)
    answered = status == 200 and bool(body.get("answer")) and bool(body.get("citations"))
    results.append(("query answered with citations", answered, f"http {status} citations {len(body.get('citations') or [])}"))

    status, body = post(
        f"{gateway}/v1/query",
        {"question": "What is the fee?", "filters": {"bank": "NoSuchBank"}},
        args.api_key,
    )
    abstained = status == 200 and body.get("abstained") is True and not body.get("citations")
    results.append(("abstention without evidence", abstained, f"http {status} reason {body.get('abstain_reason')}"))

    status, body = post(f"{gateway}/v1/query", {"question": ""}, args.api_key)
    rejected = status == 422 and body.get("error", {}).get("code") == "VALIDATION_FAILED"
    results.append(("validation rejects empty question", rejected, f"http {status}"))

    width = max(len(name) for name, _, _ in results)
    failures = 0
    for name, ok, detail in results:
        print(f"{'pass' if ok else 'FAIL'}  {name:<{width}}  {detail}")
        failures += 0 if ok else 1

    print(f"\n{len(results)} checks, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
