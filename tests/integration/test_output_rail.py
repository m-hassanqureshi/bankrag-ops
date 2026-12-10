"""GRD-02, GRD-04: ungrounded output is replaced with an abstention and a rail
that cannot evaluate fails open with an abstention, never with an answer."""

from __future__ import annotations

import importlib.util
import pathlib
import sys

from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEN = ROOT / "services" / "generation"
PACKAGE = "generation_app"
if PACKAGE not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        PACKAGE,
        GEN / "app" / "__init__.py",
        submodule_search_locations=[str(GEN / "app")],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)

from generation_app.config import Settings  # noqa: E402
from generation_app.main import create_app  # noqa: E402
from generation_app.providers.base import ProviderResult  # noqa: E402
from generation_app.rails import RailUnavailableError  # noqa: E402


class StubProvider:
    name = "stub"
    model = "stub-model"

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    async def complete(self, messages, timeout, max_tokens) -> ProviderResult:
        self.calls += 1
        return ProviderResult(
            text=self.text,
            input_tokens=9,
            output_tokens=3,
            model=self.model,
            provider=self.name,
        )


class FailingRail:
    """Input rail passes, output rail cannot evaluate."""

    version = "rail-test"
    state = "ok"

    def check_input(self, question: str) -> str | None:
        return None

    def check_output(self, answer, used_chunks, citation_chunk_ids=None) -> str | None:
        raise RailUnavailableError("output rail down")


def chunk(text: str = "The debit card replacement fee is 500.") -> dict:
    return {
        "chunk_id": "c1",
        "doc_id": "doc-1",
        "bank": "test-bank",
        "doc_type": "schedule_of_charges",
        "title": "Schedule of charges",
        "url": "https://example.test/schedule.pdf",
        "effective_date": None,
        "page": 2,
        "section": "2.1",
        "chunk_index": 0,
        "text": text,
        "score": 0.9,
    }


def post(client: TestClient):
    return client.post(
        "/v1/answer",
        json={"question": "What is the card replacement fee?", "chunks": [chunk()]},
    )


def test_grounded_answer_passes_the_output_rail():
    stub = StubProvider("The card replacement fee is 500 [1].")
    client = TestClient(create_app(settings=Settings(), providers=[stub]))
    response = post(client)
    body = response.json()
    assert response.status_code == 200
    assert body["abstained"] is False
    assert body["guardrails"]["output_rail"] == "passed"
    assert len(body["citations"]) == 1


def test_ungrounded_numeric_claim_is_blocked():
    stub = StubProvider("The card replacement fee is 750 [1].")
    client = TestClient(create_app(settings=Settings(), providers=[stub]))
    body = post(client).json()

    assert body["abstained"] is True
    assert body["abstain_reason"] == "RAIL_BLOCK"
    assert body["answer"] is None
    assert body["citations"] == []
    assert body["guardrails"]["output_rail"] == "blocked"
    assert body["guardrails"]["reason"] == "UNGROUNDED_NUMERIC_CLAIM"


def test_citation_to_missing_block_is_blocked():
    stub = StubProvider("The card replacement fee is 500 [3].")
    client = TestClient(create_app(settings=Settings(), providers=[stub]))
    body = post(client).json()

    assert body["abstained"] is True
    assert body["abstain_reason"] == "RAIL_BLOCK"
    assert body["guardrails"]["reason"] == "UNKNOWN_CITATION"


def test_output_rail_failure_abstains_instead_of_answering():
    stub = StubProvider("The card replacement fee is 500 [1].")
    client = TestClient(
        create_app(settings=Settings(), providers=[stub], rail_engine=FailingRail())
    )
    body = post(client).json()

    assert body["abstained"] is True
    assert body["abstain_reason"] == "RAIL_BLOCK"
    assert body["answer"] is None
    assert body["citations"] == []
    assert body["guardrails"]["output_rail"] == "failed"
    assert body["guardrails"]["reason"] == "RAIL_UNAVAILABLE"
    assert body["tokens"] == {"input": 9, "output": 3}
