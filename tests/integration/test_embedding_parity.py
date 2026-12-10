"""Embedding parity: indexing and querying must see the identical vector for identical text."""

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


def test_same_text_through_api_twice_gives_identical_vector():
    embedding_model.reset()
    first = CLIENT.post("/v1/embeddings", json=_body(["cash advance fee"])).json()
    second = CLIENT.post("/v1/embeddings", json=_body(["cash advance fee"])).json()
    assert first["vectors"][0] == second["vectors"][0]
    assert first["embedding_version"] == second["embedding_version"]


def test_api_vector_matches_hash_backend_when_configured():
    embedding_model.reset()
    text = "profit rate on savings"
    api = CLIENT.post("/v1/embeddings", json=_body([text])).json()
    direct = embedding_model.HashEmbedder(api["dim"]).embed([text])[0]
    assert api["vectors"][0] == direct


def test_different_texts_do_not_share_a_vector():
    embedding_model.reset()
    payload = CLIENT.post("/v1/embeddings", json=_body(["fee", "fee waiver"])).json()
    assert payload["vectors"][0] != payload["vectors"][1]


def test_model_identity_is_stable_across_calls():
    first = CLIENT.get("/v1/models/current").json()
    second = CLIENT.get("/v1/models/current").json()
    assert first == second
    assert first["normalized"] is True
