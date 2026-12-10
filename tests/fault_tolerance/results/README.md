# Fault Tolerance Results

Each file records the injection, the observed behaviour and the verdict. Verdicts use the pass
criteria in `docs/spec/test-plan.md` section 7.

| Scenario | Status | File | Note |
|---|---|---|---|
| FT-01 embedding replica fails | not run | n/a | Single embedding replica in the dev profile, no second replica to route to. Requires `--scale` with unpublished ports, which the compose file does not yet support. |
| FT-02 Qdrant node fails | not run | n/a | Cluster profile not started tonight. Single node with shard_number 1. |
| FT-03 LLM provider unavailable | pass | FT-03.md | Mock provider stopped, generation returned a typed `PROVIDER_UNAVAILABLE` chain error, gateway surfaced a 502 with `request_id`. |
| FT-04 invalid document | partial | FT-04.md | Manifest hash guard and parser rejection are unit tested. Upload of a corrupt file through the API was not exercised tonight. |
| FT-05 duplicate document | pass | FT-05.md | Second submit returned `deduplicated=true`, vector count unchanged. |
| FT-06 high concurrent load | partial | FT-06.md | 10 user run completed with 0.05 percent 5xx during warmup. Backpressure path not exercised because the rate limiter is not configured. |
| FT-07 relevant context unavailable | pass | FT-07.md | Unknown bank filter produced `abstained=true` with `NO_CONTEXT` and no citations. |
