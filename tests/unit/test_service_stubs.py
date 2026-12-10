"""Phase 5 placeholder: every stub exposes health and metrics and every container has a healthcheck."""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
SERVICES = ["gateway", "ingestion", "embedding", "retrieval", "generation", "evaluation"]


def test_every_service_exposes_health_and_metrics():
    for name in SERVICES:
        source = (ROOT / "services" / name / "app" / "main.py").read_text(encoding="utf-8")
        assert '"/health"' in source, name
        assert '"/metrics"' in source, name


def test_every_dockerfile_has_healthcheck():
    for name in SERVICES:
        dockerfile = (ROOT / "services" / name / "Dockerfile").read_text(encoding="utf-8")
        assert "HEALTHCHECK" in dockerfile, name


def test_compose_declares_all_services_and_network():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for name in SERVICES:
        assert re.search(rf"^  {name}:", compose, re.MULTILINE), name
    assert "ragnet:" in compose
    assert "qdrant:" in compose
