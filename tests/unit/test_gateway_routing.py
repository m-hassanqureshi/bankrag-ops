"""Gateway routing helpers: multi-bank fan-out detection and chunk merge."""

from __future__ import annotations

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ROUTING = ROOT / "services" / "gateway" / "app" / "routing.py"

spec = importlib.util.spec_from_file_location("gateway_routing", ROUTING)
assert spec is not None and spec.loader is not None
routing = importlib.util.module_from_spec(spec)
sys.modules.setdefault("gateway_routing", routing)
spec.loader.exec_module(routing)


def test_banks_in_question_finds_each_named_bank():
    assert routing.banks_in_question("Compare HBL, UBL and SBP fee structures") == [
        "HBL",
        "UBL",
        "SBP",
    ]
    assert routing.banks_in_question("What does hbl charge for a cheque book?") == ["HBL"]
    assert routing.banks_in_question("What is the weather tomorrow?") == []


def test_comparison_question_fans_out_to_all_known_banks():
    assert routing.retrieval_banks("Compare HBL and UBL fees") == ["HBL", "UBL"]
    assert routing.retrieval_banks("WHICH BANK HAS HIGHEST FEE FOR POS TRANSACTION") == [
        "HBL",
        "UBL",
        "SBP",
    ]
    assert routing.retrieval_banks("What PIN length is needed?") == []


def test_merge_bank_chunks_interleaves_and_deduplicates():
    hbl = [{"chunk_id": "h1", "score": 0.9}, {"chunk_id": "h2", "score": 0.8}]
    ubl = [{"chunk_id": "u1", "score": 0.7}, {"chunk_id": "u2", "score": 0.6}]
    merged = routing.merge_bank_chunks([hbl, ubl], top_k=4)
    assert [chunk["chunk_id"] for chunk in merged] == ["h1", "u1", "h2", "u2"]
    assert routing.merge_bank_chunks([[{"chunk_id": "a"}], [{"chunk_id": "a"}]], top_k=5) == [
        {"chunk_id": "a"}
    ]
