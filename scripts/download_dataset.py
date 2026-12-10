"""Fetch and verify the corpus described by data/manifest.csv.

Usage:
    python scripts/download_dataset.py --dry-run
    python scripts/download_dataset.py
    python scripts/download_dataset.py --only hbl-sobc-2027h1

Exit code 0 only when every requested row verifies. A hash mismatch is an error, never a warning.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import pathlib
import sys
import time

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifest.csv"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
REQUIRED = ["doc_id", "url", "bank", "doc_type", "title", "retrieval_date", "sha256", "licence", "local_path"]


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_rows(only: str | None) -> list[dict[str, str]]:
    if not MANIFEST.exists():
        raise SystemExit(f"manifest not found: {MANIFEST}")
    with MANIFEST.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [column for column in REQUIRED if column not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit(f"manifest missing columns: {', '.join(missing)}")
        rows = [row for row in reader if row.get("doc_id")]
    if only:
        rows = [row for row in rows if row["doc_id"] == only]
        if not rows:
            raise SystemExit(f"doc_id not in manifest: {only}")
    return rows


def download(row: dict[str, str], dry_run: bool) -> str:
    target = ROOT / row["local_path"]
    expected = row["sha256"].strip().lower()
    if target.exists():
        actual = sha256_file(target)
        if actual == expected:
            return f"ok      {row['doc_id']} already present, hash matches"
        return f"MISMATCH {row['doc_id']} present but hash {actual} != manifest"
    if dry_run:
        return f"would   {row['doc_id']} {row['url']}"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = None
    last_error = ""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/pdf,application/octet-stream,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    for attempt in range(1, 4):
        try:
            with httpx.Client(follow_redirects=True, timeout=120.0, headers=headers) as client:
                response = client.get(row["url"])
            response.raise_for_status()
            payload = response.content
            break
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < 3:
                time.sleep(2 * attempt)
    if payload is None:
        return f"FAILED  {row['doc_id']} after 3 attempts, {last_error}"
    target.write_bytes(payload)
    actual = sha256_file(target)
    if actual != expected:
        target.unlink(missing_ok=True)
        return f"MISMATCH {row['doc_id']} downloaded hash {actual} != manifest"
    return f"ok      {row['doc_id']} {len(payload)} bytes"


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch and verify the corpus snapshot")
    parser.add_argument("--dry-run", action="store_true", help="list what would happen")
    parser.add_argument("--only", default=None, help="single doc_id")
    args = parser.parse_args()

    rows = load_rows(args.only)
    failures = 0
    for row in rows:
        result = download(row, args.dry_run)
        print(result)
        if not result.startswith("ok") and not result.startswith("would"):
            failures += 1

    print(f"\n{len(rows)} rows, {failures} hash failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
