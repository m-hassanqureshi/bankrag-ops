# Live Deployment Runbook

Status: executed on 2026-12-10 for the EC2 instance, Docker Compose stack, real provider and TLS.
Vercel was not executed. See `docs/evidence/live-deployment.md` for measured results. The instance
runs at `65.0.193.134.nip.io` and the stack serves HTTPS on 443.

Target: one EC2 instance, Docker Compose, public nginx and Grafana only. ADR-0011 records the choice.

## 1. Instance

| Item | Value |
|---|---|
| Instance type | m7i-flex.large, 2 vCPU, 8 GiB, provisional until the owner confirms the free plan limit |
| AMI | Ubuntu 24.04 LTS x86_64 |
| Disk | 30 GiB gp3, enough for images and the Qdrant volume |
| Elastic IP | one, so the dashboard URL stays stable |
| IAM | no instance role; the app needs no AWS API access |

## 2. Security group

| Port | Source | Purpose |
|---|---|---|
| 22 | your IP only | SSH |
| 80 | 0.0.0.0/0 | HTTP, redirects to HTTPS |
| 443 | 0.0.0.0/0 | TLS, nginx |
| 3000 | your IP only, or through an SSO proxy | Grafana, authenticated |

Qdrant 6333, RabbitMQ 5672 and 15672, Prometheus 9090, Loki 3100 and all service ports stay closed.
The compose file binds them to 127.0.0.1 on the instance, which is still reachable only through SSH
tunnels.

## 3. Host preparation

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git ufw
sudo usermod -aG docker "$USER"   # log out and back in
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

## 4. Application

```bash
git clone https://github.com/m-hassanqureshi/bankrag-ops /opt/bankrag-ops
cd /opt/bankrag-ops
git checkout main
cp .env.example .env
```

Fill in the environment file with production values: strong `GATEWAY_API_KEY` and
`GRAFANA_ADMIN_PASSWORD`, provider keys, `GATEWAY_CORS_ORIGINS=https://<vercel-domain>`, and empty
`LLM_BASE_URL` so the real provider chain is used instead of the mock.

```bash
docker compose up --build -d
docker compose ps
python3 scripts/download_dataset.py
python3 scripts/ingest_manifest.py --api-key "$GATEWAY_API_KEY"
python3 scripts/smoke_check.py --api-key "$GATEWAY_API_KEY"
```

## 5. TLS

Until a certificate exists, nginx serves plain HTTP on port 80. Add TLS with certbot:

```bash
sudo apt-get install -y certbot
sudo certbot certonly --standalone -d <hostname>
```

Then add a 443 server block to `infra/nginx/nginx.conf` with the certificate paths, mount
`/etc/letsencrypt` into the nginx container, publish 443, reload nginx, and add a permanent redirect
from 80. The exact server block is not committed because the hostname is not fixed. This is an open
item, tracked as AQ-03 in `docs/spec/deployment.md`.

## 6. Frontend on Vercel

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| Build command | `npm run build` |
| Output | Next.js default |
| Environment | `NEXT_PUBLIC_GATEWAY_URL=https://<hostname>`, `NEXT_PUBLIC_GATEWAY_KEY=<gateway key>`, `NEXT_PUBLIC_GATEWAY_TIMEOUT_MS=60000` |

The gateway key is public by design. It is a rate limited, read only key, not a secret with write
access. If it leaks, rotate it and redeploy the frontend.

## 7. Cost guard

Before starting the instance, create an AWS Budget with a monthly limit and email alerts at 50 and 80
percent. The free plan is time and credit limited. Export the dashboards, load results and evaluation
results before the deadline so the evidence survives the instance.

## 8. Change-driven updates

On the host, after setting `.env`:

```bash
python3 scripts/ragops_pipeline.py --plan
python3 scripts/ragops_pipeline.py --steps ingest,evaluate,deploy \
  --deploy-command "docker compose up -d --build && python3 scripts/smoke_check.py --api-key $GATEWAY_API_KEY"
```

State is stored in `.ragops/state.json`. Use `--force` to rerun selected stages, or
`.github/workflows/deploy.yml` for a manual production run over SSH. Secrets for the workflow are
`EC2_HOST`, `EC2_USER`, and `EC2_SSH_KEY`.

## 9. Rollback

```bash
cd /opt/bankrag-ops
git fetch --tags
git checkout <previous-tag>
docker compose up -d --build
python scripts/smoke_check.py --api-key "$GATEWAY_API_KEY"
```

If the smoke check fails, stop the stack with `docker compose down` and keep the Qdrant volume, which
holds the indexed corpus.

## 10. What is still unverified

| Item | Why |
|---|---|
| Instance type and free plan eligibility | owner confirmation pending |
| TLS block and certificate issuance | hostname not fixed |
| Vercel deployment | no account access |
| 4 replicas at 100 users on 8 GiB | hardware not available; local ceiling measured instead |
