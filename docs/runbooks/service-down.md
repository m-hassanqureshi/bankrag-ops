# Runbook: Service down

Alert: `RagServiceDown`, critical, scrape target `up == 0` for 2 minutes.
Requirement: MON-05.

## Identify the target

```
curl -s http://localhost:9090/api/v1/targets | python -c "import json,sys; d=json.load(sys.stdin); print([t['labels']['job'] for t in d['data']['activeTargets'] if t['health']!='up'])"
docker compose ps
```

## Triage

1. `docker compose logs --tail=100 <service>` and find the first exception, not the last.
2. If the container is restarting, read its healthcheck: `docker inspect --format '{{json .State.Health}}' <container>`.
3. If the service is up but unhealthy, call its `/health` directly. Every service reports its
   dependencies, so the dependency named there is the real target.
4. If only Prometheus cannot scrape, check `infra/prometheus/prometheus.yml` target name and that the
   container is on the `ragnet` network.

## Mitigate

- `docker compose up -d <service>` restarts and re-attaches dependencies.
- A missing image means the build failed: run `docker compose build <service>` and read the error.
- Qdrant is stateful. Never delete its volume to fix a healthcheck. Check disk space first.

## Record

Copy the `up` series, the container state, and the first log lines into the incident note. Add a
fault test row if this was injected.
