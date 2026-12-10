"""Validate data/eval/questions.jsonl against the assignment quotas and the schema rules.

Usage:
    python scripts/check_eval_set.py --file data/eval/questions.jsonl

Checks: JSON validity, one object per line, unique ids, required fields, category quotas,
required_abstain flags, answerable items have a reference answer and at least one source ref,
irrelevant items may have an empty answer, eval set version is consistent.
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

QUOTAS = {
    "simple_factual": 15,
    "complex_conditional": 10,
    "cross_document": 10,
    "exclusions": 5,
    "unanswerable": 5,
    "irrelevant": 5,
}
CATEGORIES = set(QUOTAS)
ABSTAIN_CATEGORIES = {"unanswerable", "irrelevant"}
REQUIRED = ["id", "category", "question", "reference_answer", "source_refs", "required_abstain",
            "verified_by", "verified_at", "eval_set_version"]


def validate(path: pathlib.Path) -> tuple[list[str], dict[str, int]]:
    errors: list[str] = []
    counts: collections.Counter[str] = collections.Counter()

    if not path.exists():
        return [f"file not found: {path}"], dict(counts)

    seen: set[str] = set()
    versions: set[str] = set()

    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {number}: invalid JSON ({exc.msg})")
            continue

        missing = [key for key in REQUIRED if key not in item]
        if missing:
            errors.append(f"line {number}: missing {', '.join(missing)}")
            continue

        qid = str(item["id"])
        if qid in seen:
            errors.append(f"line {number}: duplicate id {qid}")
        seen.add(qid)

        category = item["category"]
        if category not in CATEGORIES:
            errors.append(f"line {number}: unknown category {category}")
        else:
            counts[category] += 1

        if item["required_abstain"] is not (category in ABSTAIN_CATEGORIES):
            errors.append(f"line {number}: required_abstain does not match category {category}")

        refs = item["source_refs"]
        if not isinstance(refs, list) or not refs:
            errors.append(f"line {number}: source_refs must be a non-empty list")
        else:
            for ref in refs:
                if not isinstance(ref, dict) or "doc_id" not in ref or "page" not in ref:
                    errors.append(f"line {number}: source ref needs doc_id and page")
                    break

        answer = str(item["reference_answer"]).strip()
        if category not in ("irrelevant",) and not answer:
            errors.append(f"line {number}: answerable item has an empty reference answer")

        if not str(item["verified_by"]).strip():
            errors.append(f"line {number}: verified_by is empty")

        if category == "cross_document":
            doc_ids = {ref.get("doc_id") for ref in refs if isinstance(ref, dict)}
            if len(doc_ids) < 2:
                errors.append(f"line {number}: cross_document needs two or more doc_id values")

        versions.add(str(item["eval_set_version"]))

    if len(versions) > 1:
        errors.append(f"eval_set_version is mixed: {sorted(versions)}")

    for category, minimum in QUOTAS.items():
        if counts[category] < minimum:
            errors.append(f"quota: {category} has {counts[category]}, needs at least {minimum}")

    return errors, dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the evaluation question set")
    parser.add_argument("--file", default="data/eval/questions.jsonl")
    args = parser.parse_args()

    path = pathlib.Path(args.file)
    if not path.is_absolute():
        path = pathlib.Path(__file__).resolve().parents[1] / path

    errors, counts = validate(path)
    total = sum(counts.values())

    print("category counts")
    for category, minimum in QUOTAS.items():
        marker = "ok " if counts.get(category, 0) >= minimum else "LOW"
        print(f"  {marker} {category:20s} {counts.get(category, 0):3d} / min {minimum}")
    print(f"  total {total}")

    if errors:
        print("\nerrors")
        for error in errors:
            print(f"  {error}")
        return 1

    print("\neval set valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
