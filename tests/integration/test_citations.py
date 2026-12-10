"""QRY-06: citations correspond to supplied chunks and carry the required fields."""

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


class StubProvider:
    name = "stub"
    model = "stub-model"

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0
        self.messages: list[dict] = []

    async def complete(self, messages, timeout, max_tokens) -> ProviderResult:
        self.calls += 1
        self.messages = messages
        return ProviderResult(
            text=self.text,
            input_tokens=11,
            output_tokens=4,
            model=self.model,
            provider=self.name,
        )


def chunk(chunk_id: str = "c1", text: str = "The debit card replacement fee is 500.") -> dict:
    return {
        "chunk_id": chunk_id,
        "doc_id": "doc-1",
        "bank": "test-bank",
        "doc_type": "schedule_of_charges",
        "title": "Schedule of charges",
        "url": "https://example.test/schedule.pdf",
        "effective_date": "2026-01-01",
        "page": 3,
        "section": "2.1 Card services",
        "chunk_index": 4,
        "text": text,
        "score": 0.91,
    }


def client_for(stub: StubProvider) -> TestClient:
    settings = Settings(prompt_version="prompt-v1")
    return TestClient(create_app(settings=settings, providers=[stub]))


def test_answer_returns_citations_for_the_used_chunks():
    stub = StubProvider("The card replacement fee is 500 [1].")
    client = client_for(stub)
    response = client.post(
        "/v1/answer",
        json={"question": "What is the card replacement fee?", "chunks": [chunk()]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["abstained"] is False
    assert body["abstain_reason"] is None
    assert body["answer"] == "The card replacement fee is 500 [1]."
    assert len(body["citations"]) == 1
    citation = body["citations"][0]
    assert citation == {
        "chunk_id": "c1",
        "doc_id": "doc-1",
        "title": "Schedule of charges",
        "page": 3,
        "section": "2.1 Card services",
        "score": 0.91,
        "url": "https://example.test/schedule.pdf",
    }
    assert body["provider"] == "stub"
    assert body["model"] == "stub-model"
    assert body["fallback_used"] is False
    assert body["tokens"] == {"input": 11, "output": 4}
    assert body["guardrails"]["input_rail"] == "passed"
    assert body["guardrails"]["output_rail"] == "passed"
    assert body["guardrails"]["rail_version"]
    assert set(body["timings"]) == {"guardrail_ms", "prompt_ms", "llm_ms"}


def test_citation_ids_are_a_subset_of_supplied_chunk_ids():
    stub = StubProvider("Fees are 500 [1] and 700 [2].")
    supplied = [
        chunk("c1", "Card replacement fee is 500."),
        chunk("c2", "Statement copy fee is 700."),
    ]
    client = client_for(stub)
    response = client.post(
        "/v1/answer", json={"question": "What are the fees?", "chunks": supplied}
    )

    body = response.json()
    supplied_ids = {item["chunk_id"] for item in supplied}
    cited = {item["chunk_id"] for item in body["citations"]}
    assert response.status_code == 200
    assert cited <= supplied_ids
    assert cited == supplied_ids


def test_health_reports_provider_configuration_and_rails():
    stub = StubProvider("unused")
    client = client_for(stub)
    response = client.get("/health")
    body = response.json()

    assert response.status_code == 200
    assert body["service"] == "generation"
    assert body["status"] == "ok"
    assert body["dependencies"]["providers"]["usable"] == 1
    assert body["dependencies"]["providers"]["total"] == 1
    assert body["dependencies"]["providers"]["configured"][0]["name"] == "stub"
    assert body["dependencies"]["rails"]["state"] == "ok"
    assert body["dependencies"]["rails"]["rail_version"]
    assert body["qdrant_required"] is False
    assert body["mode"] == "live"


def test_providers_endpoint_lists_chain_with_circuit_state():
    stub = StubProvider("unused")
    client = client_for(stub)
    body = client.get("/v1/providers").json()

    assert body["providers"] == [
        {
            "name": "stub",
            "model": "stub-model",
            "healthy": True,
            "circuit_state": "closed",
        }
    ]


def test_health_without_providers_is_unavailable():
    client = TestClient(create_app(settings=Settings(), providers=[]))
    response = client.get("/health")
    body = response.json()
    assert response.status_code == 503
    assert body["status"] == "unavailable"
    assert body["dependencies"]["providers"]["usable"] == 0


def test_request_id_is_echoed_on_success():
    stub = StubProvider("The card replacement fee is 500 [1].")
    client = client_for(stub)
    response = client.post(
        "/v1/answer",
        headers={"X-Request-ID": "req-123"},
        json={"question": "What is the card replacement fee?", "chunks": [chunk()]},
    )
    assert response.headers["X-Request-ID"] == "req-123"


def test_unknown_prompt_version_is_rejected_with_error_envelope():
    stub = StubProvider("unused")
    client = client_for(stub)
    response = client.post(
        "/v1/answer",
        json={
            "question": "What is the fee?",
            "chunks": [chunk()],
            "prompt_version": "does-not-exist",
        },
    )
    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "UNKNOWN_PROMPT_VERSION"
    assert body["error"]["request_id"]
    assert stub.calls == 0


def test_validation_error_uses_envelope_without_echoing_input():
    stub = StubProvider("unused")
    client = client_for(stub)
    response = client.post(
        "/v1/answer", json={"question": "", "chunks": [chunk()]}
    )
    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "VALIDATION_FAILED"
    assert body["error"]["type"] == "validation"
    serialised = response.text
    assert "The debit card replacement fee" not in serialised
    assert stub.calls == 0
