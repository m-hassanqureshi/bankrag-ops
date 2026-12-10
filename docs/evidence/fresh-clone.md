# Fresh clone bring-up

Date: 2026-12-10, 15:45 to 16:00 local. Purpose: prove the submission command works from a clean
checkout, not only on the machine where the stack was developed.

## Procedure

```
git clone https://github.com/m-hassanqureshi/bankrag-ops C:\Users\mhass\AppData\Local\Temp\opencode\clone-test
cd clone-test
git checkout develop            # commit 5d01abe
docker compose up --build -d
docker compose ps
```

No `.env` was created. Defaults applied: gateway API key `dev-key`, mock LLM enabled, Grafana
`admin/admin`. The data volume was then emptied by deleting the `chunks` collection so ingestion
started from zero.

## Results

| Step | Observation |
|---|---|
| Build and start | exit 0, 13 containers, all healthy apart from nginx still in `health: starting` at the 25 second mark, healthy afterwards |
| Gateway health | HTTP 200 |
| Corpus download | 6 of 6 verified after fixing the downloader, see below |
| Ingestion | 6 of 6 succeeded, 2 + 226 + 66 + 8 + 96 + 225 chunks |
| Collection | 623 points, shard_number 2, replication_factor 1 |
| Smoke check | `10 checks, 0 failed` |

## Defects found by this test

| Defect | Effect | Fix |
|---|---|---|
| `download_dataset.py` used urllib and crashed the whole run on the first HTTP error | a single blocked URL aborted the download of the remaining documents | per-row error capture, three attempts with backoff, non-zero exit at the end |
| HBL documents returned a 302 redirect loop to urllib | 3 of 6 documents could not be fetched on a fresh clone | switched to httpx with `follow_redirects=True` and browser-like headers, verified 6 of 6 |
| Ingestion reported `FILE_NOT_FOUND` for every document | correct behaviour: the container mounts `./data`, and the files were absent because the download had failed | no code change, the ordering is now explicit in the README first-run sequence |

## Notes

- This run happened before the text quality gate. At that time all six documents produced 623 chunks.
  The SBP copy was later rejected as unreadable and the live collection holds 398 chunks; the
  bring-up procedure itself is unchanged.
- The clone shares the Compose project name and volumes with the development checkout, so the
  collection delete also cleared the development data. Both were re-ingested afterwards, 623 points
  either way.
- Downloading requires `httpx`, which is in `requirements-dev.txt`. The README now tells the reader to
  install dev requirements before running the scripts.
