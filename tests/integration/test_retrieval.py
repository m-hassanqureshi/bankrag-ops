"""Integration tests for the retrieval service against a live Qdrant.

Skips cleanly when Qdrant is unreachable. Vectors are 384-dim and cosine-normalised like the real
embedding output, so scores stay in the cosine range without loading a model.
"""

import os
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest

QDRANT_URL = os.environ.get("QDRANT_URL", "http://127.0.0.1:6333").rstrip("/")
os.environ["QDRANT_URL"] = QDRANT_URL
os.environ.setdefault("QDRANT_COLLECTION", "chunks")
os.environ["RETRIEVAL_SCORE_THRESHOLD"] = ""
os.environ["EMBEDDING_DIM"] = "384"


def _qdrant_reachable() -> bool:
    try:
        response = httpx.get(f"{QDRANT_URL}/collections", timeout=1.5)
        return response.status_code < 500
    except Exception:  # noqa: BLE001 - unreachable is a skip, not a failure
        return False


pytestmark = pytest.mark.skipif(
    not _qdrant_reachable(), reason=f"Qdrant unreachable at {QDRANT_URL}"
)

SERVICE_DIR = Path(__file__).resolve().parents[2] / "services" / "retrieval"

for _name in [item for item in sys.modules if item == "app" or item.startswith("app.")]:
    del sys.modules[_name]
if str(SERVICE_DIR) in sys.path:
    sys.path.remove(str(SERVICE_DIR))
sys.path.insert(0, str(SERVICE_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app import main as retrieval_main  # noqa: E402

CLIENT = TestClient(retrieval_main.app)

DIM = 384
QUERY_VECTOR = [1.0] + [0.0] * (DIM - 1)


def _vector(position: int, weight: float = 1.0) -> list:
    vector = [0.0] * DIM
    vector[position] = weight
    if position == 1:
        vector[0] = (1.0 - weight * weight) ** 0.5
    return vector


def _payload(chunk_id, doc_id, bank, doc_type, effective_date, chunk_index, text, page=1, section=None):
    return {
        "doc_id": doc_id,
        "bank": bank,
        "doc_type": doc_type,
        "effective_date": effective_date,
        "page": page,
        "section": section,
        "chunk_id": chunk_id,
        "chunk_index": chunk_index,
        "title": f"{bank} {doc_type}",
        "url": f"https://example.test/{doc_id}.pdf",
        "text": text,
    }


@pytest.fixture(scope="module")
def collection():
    from qdrant_client import QdrantClient, models

    client = QdrantClient(url=QDRANT_URL, timeout=60)
    name = f"test_retrieval_{uuid.uuid4().hex[:8]}"
    try:
        client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE),
        )
        client.upsert(
            collection_name=name,
            points=[
                models.PointStruct(
                    id=1,
                    vector=_vector(0),
                    payload=_payload(
                        "hbl-terms:0", "hbl-terms", "HBL", "terms", "2024-01-01", 0, "annual fee"
                    ),
                ),
                models.PointStruct(
                    id=2,
                    vector=_vector(1, 0.6),
                    payload=_payload(
                        "hbl-circular:0",
                        "hbl-circular",
                        "HBL",
                        "circular",
                        "2023-06-01",
                        0,
                        "policy rate",
                        section="2",
                    ),
                ),
                models.PointStruct(
                    id=3,
                    vector=_vector(1),
                    payload=_payload(
                        "ubl-terms:0", "ubl-terms", "UBL", "terms", "2024-05-01", 0, "minimum due"
                    ),
                ),
            ],
        )
        yield name
    finally:
        try:
            client.delete_collection(name)
        except Exception:  # noqa: BLE001 - teardown must not mask the test result
            pass
        finally:
            client.close()


def test_retrieve_returns_ranked_chunks_with_stats(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={"query_vector": QUERY_VECTOR, "top_k": 5, "collection": collection},
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["chunks"]) == 3
    assert payload["chunks"][0]["chunk_id"] == "hbl-terms:0"
    assert payload["chunks"][0]["score"] >= payload["chunks"][1]["score"]
    assert payload["stats"]["returned"] == 3
    assert payload["stats"]["candidates_scanned"] == 3
    assert payload["stats"]["collection"] == collection
    assert payload["stats"]["qdrant_latency_ms"] >= 0
    chunk = payload["chunks"][0]
    for key in (
        "chunk_id",
        "doc_id",
        "bank",
        "doc_type",
        "title",
        "url",
        "effective_date",
        "page",
        "section",
        "chunk_index",
        "text",
        "score",
    ):
        assert key in chunk


def test_bank_filter_applies_before_scoring(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={
            "query_vector": QUERY_VECTOR,
            "top_k": 5,
            "collection": collection,
            "filters": {"bank": "UBL"},
        },
    )
    assert response.status_code == 200
    chunks = response.json()["chunks"]
    assert len(chunks) == 1
    assert chunks[0]["bank"] == "UBL"
    assert chunks[0]["chunk_id"] == "ubl-terms:0"


def test_doc_type_filter(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={
            "query_vector": QUERY_VECTOR,
            "top_k": 5,
            "collection": collection,
            "filters": {"doc_type": "circular"},
        },
    )
    assert response.status_code == 200
    chunks = response.json()["chunks"]
    assert [chunk["chunk_id"] for chunk in chunks] == ["hbl-circular:0"]


def test_effective_date_range_filter(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={
            "query_vector": QUERY_VECTOR,
            "top_k": 5,
            "collection": collection,
            "filters": {"effective_date_from": "2024-01-01", "effective_date_to": "2024-12-31"},
        },
    )
    assert response.status_code == 200
    chunks = response.json()["chunks"]
    ids = {chunk["chunk_id"] for chunk in chunks}
    assert ids == {"hbl-terms:0", "ubl-terms:0"}
    assert all(chunk["effective_date"] >= "2024-01-01" for chunk in chunks)


def test_top_k_limits_returned_chunks(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={"query_vector": QUERY_VECTOR, "top_k": 1, "collection": collection},
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["chunks"]) == 1
    assert payload["stats"]["returned"] == 1


def test_score_threshold_can_return_empty_list(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={
            "query_vector": QUERY_VECTOR,
            "top_k": 5,
            "collection": collection,
            "score_threshold": 1.5,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["chunks"] == []
    assert payload["stats"]["returned"] == 0


def test_both_query_forms_rejected(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={
            "query_vector": QUERY_VECTOR,
            "query_text": "fee",
            "top_k": 5,
            "collection": collection,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_QUERY"


def test_neither_query_form_rejected(collection):
    response = CLIENT.post("/v1/retrieve", json={"top_k": 5, "collection": collection})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_QUERY"


def test_wrong_vector_dimension_rejected(collection):
    response = CLIENT.post(
        "/v1/retrieve",
        json={"query_vector": [0.1, 0.2], "top_k": 5, "collection": collection},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_VECTOR_DIM"


def test_missing_collection_returns_typed_503():
    missing = f"missing_{uuid.uuid4().hex[:8]}"
    response = CLIENT.post(
        "/v1/retrieve",
        json={"query_vector": QUERY_VECTOR, "top_k": 5, "collection": missing},
    )
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "COLLECTION_NOT_FOUND"
    assert error["type"] == "unavailable"
    assert error["retryable"] is True


def test_collection_info(collection):
    response = CLIENT.get(f"/v1/collections/{collection}")
    assert response.status_code == 200
    info = response.json()
    assert info["name"] == collection
    assert info["dim"] == DIM
    assert info["shard_number"] >= 1
    assert info["replication_factor"] >= 1
    assert info["status"] in ("green", "yellow", "red")
    deadline = time.time() + 3.0
    while info["vector_count"] < 3 and time.time() < deadline:
        time.sleep(0.1)
        info = CLIENT.get(f"/v1/collections/{collection}").json()
    assert info["vector_count"] >= 3


def test_missing_collection_info_returns_404():
    missing = f"missing_{uuid.uuid4().hex[:8]}"
    response = CLIENT.get(f"/v1/collections/{missing}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "COLLECTION_NOT_FOUND"


def test_health_reports_qdrant_and_metrics():
    health = CLIENT.get("/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["service"] == "retrieval"
    assert payload["dependencies"]["qdrant"]["status"] == "ok"
    assert payload["dependencies"]["qdrant"]["latency_ms"] >= 0
    metrics = CLIENT.get("/metrics")
    assert metrics.status_code == 200
    assert "rag_service_requests_total" in metrics.text
