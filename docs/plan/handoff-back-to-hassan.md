# Handoff back to Hassan

Date: 2026-12-10. From: Aaliyan. To: Hassan.

Aaliyan cannot advance Jobs 2 and 3 on his machine: Docker Desktop will not start because
WSL2 is not installed, and he has no judge API key. Jobs 1 and 4 are complete and in pull
requests. This file is the handover so Hassan can continue from exactly what Aaliyan built.

Note: PRs #46, #47 and #49 are already merged into develop as of this writing. Only this
handoff document (PR #50) remains open.

## Completed by Aaliyan

| Job | PR | State |
|---|---|---|
| 1. Verify the 50 reference answers | #47 | done, three citation page fixes, verified_by set |
| 4. Capacity ceiling write-up | #46 | done |
| 2. Ragas runner | #49 | drafted, not executed, needs a judge key |

## Job 2 handover

What exists: `scripts/run_ragas.py` and `scripts/requirements-ragas.txt` (PR #49). The runner
lives under `scripts/` to respect the `services/**` boundary. Per answerable question it collects
the gateway answer (`POST /v1/query`), the retrieved contexts (`POST /v1/retrieve`), and the
reference context from the cited pages in the local PDFs, then scores the five EVAL-02 metrics
(answer relevancy, faithfulness, context precision, context recall, answer correctness) with a
gemini judge and writes `services/evaluation/results/eval_<run>.json` in the evaluation service
shape. It is resumable per question via a checkpoint under `data/eval/` (EVAL-08).

The judge is intentionally distinct from generation (EVAL-07): generation stays on the mock LLM,
the judge is gemini. The judge key is `GEMINI_API_KEY`, model `EVAL_JUDGE_MODEL`, both from `.env`.

To finish Job 2 on a machine that runs Docker:

1. Set `GEMINI_API_KEY` and `EVAL_JUDGE_MODEL` in `.env`.
2. `python -m pip install -r scripts/requirements-ragas.txt`
3. `python scripts/run_ragas.py --questions questions.jsonl --version eval-v1`
4. Commit the result file with the run id.

Caveats for Hassan:
- The runner compiles and its no-key failure path is verified, but the Ragas scoring path is
  untested here because Ragas is not installed and the stack cannot run. Expect version churn:
  pin Ragas and LangChain if the import or the metric names shift.
- `noise_sensitivity` is left null; EVAL-02 names only the five metrics above.
- The `.env` Aaliyan prepared sets `EVAL_JUDGE_PROVIDER=gemini`, `EVAL_JUDGE_MODEL=gemini-2.5-flash`,
  `RAGAS_ENABLED=true`. If gemini-2.5-flash 404s, use a current free Flash model such as
  gemini-3.5-flash-lite or gemini-2.5-flash-lite.

If Hassan prefers the Ragas judge inside `services/evaluation` rather than a host-side script,
`scripts/run_ragas.py` documents the exact data flow and metric set to port.

## Job 3 handover

Nothing new was built. Aaliyan followed the instruction "do not rebuild the dashboards": three
candidate dashboard files (rag-qdrant, rag-llm, rag-guardrails) were drafted locally and then
discarded rather than pushed, because the existing boards already cover those signals.

Remaining for Job 3:
- Confirm the five dashboards render and use catalogue metric names (needs Docker).
- Add the queue backlog alert threshold once a backlog load run exists. The RagQueueBacklog rule
  already exists in `infra/prometheus/rules/rag-alerts.yml` with an unset threshold, so only the
  measured threshold and the run reference are missing.

## Blockers on Aaliyan's machine

| Blocker | Effect |
|---|---|
| WSL2 not installed | Docker Desktop engine cannot start, so no live stack, no load runs, no dashboard render check |
| No Gemini API key | Ragas judge cannot run |
| No judge key means Job 2 cannot produce a non-null run file | see Job 2 handover |

Everything Aaliyan built is on his fork `aaliyanasim/bankrag-ops` and open as PRs #46, #47 and
#49 into `develop`. Nothing is left uncommitted; `.env` and `data/raw/` are intentionally not
tracked.
