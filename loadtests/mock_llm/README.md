# Mock LLM

Deterministic OpenAI compatible stub for infrastructure load tests.

Covers: LOAD-05, LOAD-07, LOAD-08. It measures our services only. It does not
measure LLM quality, LLM latency or provider throughput.

## What it does

| Item | Value |
|---|---|
| Endpoint | `POST /v1/chat/completions` |
| Ops endpoints | `GET /health`, `GET /metrics` |
| Port | 8090 |
| Shape | OpenAI chat completion with `id`, `object`, `created`, `model`, `choices`, `usage` |
| Answer | Deterministic text that quotes the first context block id found in the prompt |
| Tokens | Estimate: character length divided by 4, floor of 1 for non-empty text, 0 for empty text |

The token numbers are an estimate for cost and counter plumbing only. They are
not tokenizer output and must not be compared with a provider token count.

## Run locally

```bash
cd loadtests/mock_llm
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8090
```

Linux and macOS use `source .venv/bin/activate`.

## Run as a container

```bash
docker build -t bank-rag-mock-llm:1.0.0 loadtests/mock_llm
docker run --rm -p 8090:8090 bank-rag-mock-llm:1.0.0
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `MOCK_LLM_MODE` | `ok` | `ok`, `500`, `429` or `slow` |
| `MOCK_LLM_LATENCY_MS` | `0` | Fixed sleep before a successful answer, in milliseconds. 0 disables the sleep |
| `MOCK_LLM_SLOW_MS` | `3000` | Sleep used by `slow` mode, in milliseconds |
| `MOCK_LLM_RETRY_AFTER` | `1` | Retry-After seconds returned in `429` mode |
| `MOCK_LLM_MODEL` | `mock-llm-1` | Model name echoed in the response when the request omits one |

Request headers override the mode per call:

| Header | Meaning |
|---|---|
| `X-Mock-Mode` | `ok`, `500`, `429` or `slow` for this request only |
| `X-Mock-Retry-After` | Retry-After seconds for a `429` response |

## Examples

```bash
curl -s http://127.0.0.1:8090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"mock-llm-1","messages":[{"role":"user","content":"chunk_id: sbp-circular-2024-01 page 3"}]}'
```

```bash
curl -i http://127.0.0.1:8090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Mock-Mode: 429" \
  -H "X-Mock-Retry-After: 5" \
  -d '{"messages":[{"role":"user","content":"hello"}]}'
```

## Reporting rule

Any run that uses this service is a mock run. Report it under its own heading,
name the mock mode in the metadata header, and never present its latency,
throughput or token counts as LLM performance (LOAD-05, LOAD-08).

## Limits

- No streaming.
- No tool calls, logprobs, seed or provider specific fields.
- The answer text is fixed. It is not a factual answer and carries no citation.
- `/metrics` is a small hand written Prometheus exposition, not the full client library.
