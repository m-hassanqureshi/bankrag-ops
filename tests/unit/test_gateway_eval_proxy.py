"""Gateway evaluation proxy: forwards /v1/evals paths to the evaluation service."""

from __future__ import annotations

import asyncio
import importlib.util
import pathlib
import sys
from types import SimpleNamespace

from prometheus_client import REGISTRY

ROOT = pathlib.Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "services" / "gateway" / "app" / "main.py"

sys.path.insert(0, str(GATEWAY.parent))
spec = importlib.util.spec_from_file_location("gateway_main_eval_under_test", GATEWAY)
gateway = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(gateway)
for collector in list(REGISTRY._collector_to_names):
    if any(name.startswith("rag_") for name in REGISTRY._collector_to_names[collector]):
        REGISTRY.unregister(collector)


def test_evaluation_proxy_forwards_path_and_body(monkeypatch):
    calls: list[tuple[str, str, bytes]] = []

    class FakeResponse:
        status_code = 202
        content = b'{"run_id":"run-1"}'
        headers = {"content-type": "application/json"}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def request(self, method, url, content=None, headers=None):
            calls.append((method, url, content or b""))
            return FakeResponse()

    class FakeRequest:
        method = "POST"
        headers = {"content-type": "application/json"}
        state = SimpleNamespace(request_id="req-eval-1")

        async def body(self):
            return b'{"questions_file":"smoke.jsonl"}'

    monkeypatch.setattr(gateway, "EVALUATION_URL", "http://evaluation:8085")
    monkeypatch.setattr(gateway.httpx, "AsyncClient", FakeAsyncClient)

    response = asyncio.run(gateway.evaluation_proxy("runs", FakeRequest()))

    assert response.status_code == 202
    assert calls == [("POST", "http://evaluation:8085/v1/runs", b'{"questions_file":"smoke.jsonl"}')]
    assert b"run-1" in response.body
