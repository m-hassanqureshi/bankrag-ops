# Live deployment evidence

Date: 2026-12-10. Host: AWS EC2, 2 vCPU, 7.6 GiB RAM, 28 GB root volume.
Public hostname: `65.0.193.134.nip.io` (nip.io maps the name to the instance address).

An Elastic IP was attached on 2026-12-10. The address moved from `15.206.148.100` to
`65.0.193.134` on the same instance, and the certificate was reissued for the new name.

## What runs

`docker compose -f docker-compose.yml -f docker-compose.real.yml -f docker-compose.tls.yml up --build -d`
starts 16 containers. Generation runs Groq in live mode with model `qwen/qwen3.8-27b`. The earlier
model hit its 200,000 token daily cap; this model has a separate allowance, measured at 330 ms for
a five-citation answer.

| Item | Value |
|---|---|
| Generation provider | Groq live, model qwen/qwen3.8-27b, circuit closed |
| Corpus | 398 vectors in collection `chunks`, 384 dimensions |
| Documents | 5 legible; the SBP guideline copy is rejected as unparseable |
| TLS | Let's Encrypt certificate for `65.0.193.134.nip.io`, verified from an external host, `ssl_verify_result 0`, expires 2027-03-10 |
| Renewal | webroot at `/var/www/certbot`, mounted into nginx; the challenge token is served over HTTP. A `certbot renew --dry-run` did not finish within 180 s, so the full renewal path is not verified |
| Grafana | `https://65.0.193.134.nip.io/grafana/`, redirects to login, 302 |
| Frontend | `https://bankrag-frontend.vercel.app`, 200, gateway CORS allows this origin |

## Measured checks, from outside the instance

| Check | Command | Result |
|---|---|---|
| HTTPS health | `curl https://65.0.193.134.nip.io/health` | 200 |
| HTTP redirect | `curl http://65.0.193.134.nip.io/` | 301 to HTTPS |
| Grafana | `curl https://65.0.193.134.nip.io/grafana/` | 302 to `/grafana/login` |
| Certificate | `curl -w '%{ssl_verify_result}'` | 0 |
| Smoke suite | `python3 scripts/smoke_check.py` on the host | 10 checks, 0 failed |

## Real provider answers

| Question | Citations | Latency |
|---|---|---|
| Mobile number requirement for Konnect BB Account | 5 | 828 ms |
| PIN length for Konnect BB Account | 5 | 613 ms |
| Charges for HBL Konnect | 0, abstained | 2521 ms |

The third question is not answerable from the indexed text and the model abstained with
`NO_CONTEXT` instead of inventing a fee. That is the intended behavior with a real model.

## Changes needed to make this work

| Change | Reason |
|---|---|
| `docker-compose.real.yml` | base compose defaults `LLM_BASE_URL` to the mock LLM, and an empty value is treated as unset |
| `docker-compose.tls.yml` and `infra/nginx/nginx.tls.conf.template` | 443 listener, ACME path, HTTP redirect, Grafana subpath |
| Smoke question changed to one the corpus answers | the old question, "What did the addendum waive?", is not supported by the retrieved chunks, so a real model correctly emits `NO_ANSWER` where the mock fabricated an answer |

## Not done

| Item | State |
|---|---|
| Vercel frontend | deployed at `https://bankrag-frontend.vercel.app`, AQ-07 closed |
| Custom domain | using nip.io, AQ-06 |
| Ragas metrics | partial, 7 of 32 answerable judged before quota, see `docs/evidence/eval-ragas-partial.md` |
| Free plan credit and expiry | not checked, AQ-08 |
| Instance region | not confirmed from instance metadata in this session |
