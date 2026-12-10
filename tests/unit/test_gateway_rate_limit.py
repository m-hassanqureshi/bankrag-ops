"""Gateway rate limiter: token bucket semantics and the 429 envelope."""

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "services" / "gateway" / "app" / "main.py"


@pytest.fixture(scope="module")
def gateway():
    sys.path.insert(0, str(GATEWAY.parent))
    spec = importlib.util.spec_from_file_location("gateway_main_under_test", GATEWAY)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def reset_limiter(gateway):
    gateway._buckets.clear()
    yield
    gateway._buckets.clear()


def test_bucket_allows_burst_then_rejects(gateway):
    gateway.RATE_LIMIT_PER_MIN = 2
    gateway.RATE_LIMIT_BURST = 2

    verdicts = [gateway._allow("client-a")[0] for _ in range(3)]
    assert verdicts == [True, True, False]

    allowed, retry_after = gateway._allow("client-a")
    assert allowed is False
    assert retry_after > 0


def test_clients_are_isolated(gateway):
    gateway.RATE_LIMIT_PER_MIN = 1
    gateway.RATE_LIMIT_BURST = 1

    assert gateway._allow("a")[0] is True
    assert gateway._allow("a")[0] is False
    assert gateway._allow("b")[0] is True


def test_disabled_limiter_never_rejects(gateway):
    gateway.RATE_LIMIT_PER_MIN = 0

    assert all(gateway._allow("any")[0] for _ in range(50))


def test_429_envelope_shape(gateway):
    response = gateway.error(429, "RATE_LIMITED", "throttled", "rate above limit", "req-1", retryable=True)

    assert response.status_code == 429
    body = json.loads(response.body)
    assert body["error"]["code"] == "RATE_LIMITED"
    assert body["error"]["type"] == "throttled"
    assert body["error"]["retryable"] is True
    assert body["error"]["request_id"] == "req-1"
