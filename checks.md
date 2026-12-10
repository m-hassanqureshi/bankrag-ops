# Checks

| Requirement | Check | Verdict | Evidence |
|---|---|---|---|
| ARCH-07 | `docker compose config --quiet` | pass | exit 0 on 2026-12-10 13:10 local |
| ARCH-07 | `docker compose up --build -d` reaches all healthy | pending | Docker daemon starting at time of writing |
| ARCH-08 | every stub exposes `/health` and `/metrics` | pass | `python -m pytest tests/unit -q` |
| ARCH-06 | no secret committed | pending | gitleaks arrives in T-002 |
| SCALE-07 | monitoring stack starts with the app | pending | depends on compose up |
| SUB-11 | no emoji, no em dash in docs | pass | scan across `docs/` returns zero |
