"""Unit tests for the embedding service. Hash backend only, no network, no model download."""

import math
import os
import sys
from pathlib import Path

os.environ["EMBEDDING_BACKEND"] = "hash"
os.environ.pop("EMBEDDING_REVISION", None)
os.environ.pop("EMBEDDING_VERSION", None)

SERVICE_DIR = Path(__file__).resolve().parents[2] / "services" / "embedding"


def _load_app():
    for name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
        del sys.modules[name]
    if str(SERVICE_DIR) in sys.path:
        sys.path.remove(str(SERVICE_DIR))
    sys.path.insert(0, str(SERVICE_DIR))
    from app import main, model

    return main, model


MAIN, MODEL = _load_app()

from fastapi.testclient import TestClient  # noqa: E402

CLIENT = TestClient(MAIN.app)


def _settings():
    return MODEL.get_settings()


def _body(texts):
    settings = _settings()
    return {
        "texts": texts,
        "model": settings.model,
        "embedding_version": settings.embedding_version,
    }


def test_hash_embedder_is_deterministic_and_normalised():
    MODEL.reset()
    embedder = MODEL.get_embedder(_settings())
    first = embedder.embed(["annual fee waiver"])
    second = embedder.embed(["annual fee waiver"])
    assert first == second
    assert len(first[0]) == 384
    assert math.isclose(math.sqrt(sum(value * value for value in first[0])), 1.0, rel_tol=1e-9)


def test_hash_embedder_distinguishes_texts():
    MODEL.reset()
    embedder = MODEL.get_embedder(_settings())
    assert embedder.embed(["fee"])[0] != embedder.embed(["interest"])[0]


def test_embeddings_contract_shape():
    MODEL.reset()
    response = CLIENT.post("/v1/embeddings", json=_body(["card terms", "late payment fee"]))
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"vectors", "dim", "model", "embedding_version", "model_revision", "usage"}
    assert payload["dim"] == 384
    assert len(payload["vectors"]) == 2
    assert all(len(vector) == 384 for vector in payload["vectors"])
    assert payload["usage"] == {"texts": 2, "tokens": None}
    assert payload["embedding_version"] == _settings().embedding_version
    assert payload["model_revision"] == "hash-v1"


def test_identical_text_returns_identical_vector_over_http():
    MODEL.reset()
    first = CLIENT.post("/v1/embeddings", json=_body(["minimum due"])).json()["vectors"][0]
    second = CLIENT.post("/v1/embeddings", json=_body(["minimum due"])).json()["vectors"][0]
    assert first == second


def test_batch_above_cap_is_rejected_not_split(monkeypatch):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "2")
    MODEL.reset()
    response = CLIENT.post("/v1/embeddings", json=_body(["a", "b", "c"]))
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "BATCH_TOO_LARGE"
    assert error["type"] == "validation"
    assert error["details"]["batch_size_limit"] == 2
    assert "vectors" not in response.json()


def test_request_at_cap_is_accepted(monkeypatch):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "2")
    MODEL.reset()
    response = CLIENT.post("/v1/embeddings", json=_body(["a", "b"]))
    assert response.status_code == 200
    assert response.json()["usage"]["texts"] == 2


def test_model_mismatch_is_rejected():
    settings = _settings()
    body = {
        "texts": ["x"],
        "model": "some/other-model",
        "embedding_version": settings.embedding_version,
    }
    response = CLIENT.post("/v1/embeddings", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MODEL_MISMATCH"


def test_embedding_version_mismatch_is_rejected():
    settings = _settings()
    body = {
        "texts": ["x"],
        "model": settings.model,
        "embedding_version": "bge-small-en-v1.5@old",
    }
    response = CLIENT.post("/v1/embeddings", json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "EMBEDDING_VERSION_MISMATCH"
    assert error["details"]["expected"] == settings.embedding_version


def test_empty_batch_is_rejected():
    response = CLIENT.post("/v1/embeddings", json=_body([]))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_extra_fields_are_rejected():
    body = _body(["x"])
    body["unexpected"] = True
    response = CLIENT.post("/v1/embeddings", json=body)
    assert response.status_code == 422


def test_models_current_contract_shape():
    response = CLIENT.get("/v1/models/current")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"model", "revision", "dim", "embedding_version", "normalized"}
    assert payload["normalized"] is True
    assert payload["dim"] == 384


def test_health_reports_model_loaded():
    MODEL.reset()
    before = CLIENT.get("/health").json()
    assert before["model_loaded"] is False
    assert before["model_ready"] is False
    assert before["dim"] is None
    assert before["status"] == "degraded"

    assert CLIENT.post("/v1/embeddings", json=_body(["x"])).status_code == 200

    after = CLIENT.get("/health").json()
    assert after["model_loaded"] is True
    assert after["model_ready"] is True
    assert after["dim"] == 384
    assert after["status"] == "ok"


def test_metrics_are_exposed():
    response = CLIENT.get("/metrics")
    assert response.status_code == 200
    assert "rag_service_requests_total" in response.text
    assert "rag_embedding_texts_total" in response.text
