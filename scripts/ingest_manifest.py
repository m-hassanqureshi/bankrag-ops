"""Submit every manifest row through the gateway and report job outcomes.

Usage:
    python scripts/ingest_manifest.py --gateway http://localhost:8080 --api-key "$GATEWAY_API_KEY"
    python scripts/ingest_manifest.py --only hbl-rda-addendum-2026
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


def call(url: str, payload: dict | None, key: str, method: str = "POST") -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if key:
        request.add_header("X-API-Key", key)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body}


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest manifest documents through the gateway")
    parser.add_argument("--gateway", default="http://localhost:8080")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--only", default=None)
    parser.add_argument("--wait", type=int, default=900, help="seconds to wait per job")
    args = parser.parse_args()

    gateway = args.gateway.rstrip("/")
    rows = list(csv.DictReader((ROOT / "data" / "manifest.csv").open(encoding="utf-8")))
    if args.only:
        rows = [row for row in rows if row["doc_id"] == args.only]

    failures = 0
    for row in rows:
        payload = {
            "manifest_row_id": row["doc_id"],
            "doc_id": row["doc_id"],
            "url": row["url"],
            "bank": row["bank"],
            "doc_type": row["doc_type"],
            "title": row["title"],
            "sha256": row["sha256"],
        }
        status, body = call(f"{gateway}/v1/ingest", payload, args.api_key)
        if status not in (200, 202):
            print(f"reject  {row['doc_id']} {status} {body}")
            failures += 1
            continue

        job_id = body.get("job_id")
        print(f"submit  {row['doc_id']} job={job_id} duplicate={body.get('deduplicated')}")

        deadline = time.time() + args.wait
        while time.time() < deadline:
            status, job = call(f"{gateway}/v1/ingest/jobs/{job_id}", None, args.api_key, "GET")
            state = job.get("status")
            if state in ("succeeded", "partial", "failed"):
                print(f"result  {row['doc_id']} {state} chunks={job.get('chunks_indexed')} errors={len(job.get('errors') or [])}")
                if state != "succeeded":
                    failures += 1
                break
            time.sleep(3)
        else:
            print(f"timeout {row['doc_id']} job={job_id}")
            failures += 1

    print(f"\n{len(rows)} documents, {failures} not succeeded")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
