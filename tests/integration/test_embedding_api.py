"""Integration tests for the embedding HTTP API. Hash backend, no model download."""

import os
import sys
from pathlib import Path

os.environ["EMBEDDING_BACKEND"] = "hash"
os.environ.pop("EMBEDDING_VERSION", None)

SERVICE_DIR = Path(__file__).resolve().parents[2] / "services" / "embedding"

for _name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
    del sys.modules[_name]
if str(SERVICE_DIR) in sys.path:
    sys.path.remove(str(SERVICE_DIR))
sys.path.insert(0, str(SERVICE_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app import main as embedding_main  # noqa: E402
from app import model as embedding_model  # noqa: E402

CLIENT = TestClient(embedding_main.app)


def _body(texts):
    settings = embedding_model.get_settings()
    return {
        "texts": texts,
        "model": settings.model,
        "embedding_version": settings.embedding_version,
    }


def test_embedding_api_returns_one_vector_per_text():
    embedding_model.reset()
    response = CLIENT.post("/v1/embeddings", json=_body(["minimum payment", "late fee"]))
    assert response.status_code == 200
    payload = response.json()
    assert payload["dim"] == 384
    assert len(payload["vectors"]) == 2
    assert payload["usage"]["texts"] == 2
    assert all(len(vector) == 384 for vector in payload["vectors"])


def test_embedding_api_rejects_oversized_batch(monkeypatch):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "1")
    embedding_model.reset()
    response = CLIENT.post("/v1/embeddings", json=_body(["a", "b"]))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "BATCH_TOO_LARGE"


def test_health_and_metrics_are_available():
    embedding_model.reset()
    health = CLIENT.get("/health")
    assert health.status_code == 200
    assert health.json()["service"] == "embedding"
    assert "model_loaded" in health.json()
    metrics = CLIENT.get("/metrics")
    assert metrics.status_code == 200
    assert "rag_embedding_texts_total" in metrics.text
