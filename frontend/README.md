# Frontend

Minimal Next.js 14 app router frontend for the gateway. Covers: FE-01 to FE-05,
ADR-0014. It calls only `POST /v1/query` on the public gateway over HTTPS and
renders exactly what the gateway returned.

## Files

| Path | Purpose |
|---|---|
| `app/layout.tsx`, `app/page.tsx` | Static shell |
| `components/QueryForm.tsx` | Question input, submit, states, stage timings |
| `components/AnswerCard.tsx` | Answer and abstention states |
| `components/CitationList.tsx` | Citations with page and section |
| `lib/gateway.ts` | The only gateway client module |
| `lib/types.ts` | Response types mirrored from `docs/spec/contracts/query-response.schema.json` |
| `public/icons/*.svg` | Source assets for the send, spinner and alert icons |

The icons are inlined as SVG in the components so they inherit `currentColor`
and need no extra request. The files in `public/icons/` are the canonical
drawings; the inlined markup matches them. No icon font, no icon CDN, no emoji.

## Environment contract

| Variable | Required | Meaning |
|---|---|---|
| `NEXT_PUBLIC_GATEWAY_URL` | yes | Gateway base URL, for example `https://gateway.example.com` |
| `NEXT_PUBLIC_GATEWAY_KEY` | no | Browser key issued for this frontend, sent as `X-API-Key` |
| `NEXT_PUBLIC_GATEWAY_TIMEOUT_MS` | no | Client abort timeout, default 30000 |

Only `NEXT_PUBLIC_` values are read. They are public by definition and are
compiled into the bundle. No other secret exists in this directory (FE-02).

## Build and run

```bash
cd frontend
npm install --no-audit --no-fund
npm run build
```

`next.config.mjs` sets `output: 'export'`, so the build writes a static site to
`out/`. Deploy that directory to any static host, with the three environment
values set at build time.

Local development:

```bash
cd frontend
npm run dev
```

## Deployment and rollback

| Item | Value |
|---|---|
| Build command | `npm run build` |
| Output | `out/` (static export) |
| Environment | Values in the table above, set before the build |
| Rollback | Redeploy the previous successful `out/` bundle or the previous commit; no server state to migrate |

## Accessibility

- Labels on every input, visible focus outlines, keyboard path for every action.
- Status and error regions use `aria-live` and `role="alert"`.
- Contrast ratios computed from the palette in `app/globals.css`:

| Pair | Ratio |
|---|---|
| Body text `#111827` on `#ffffff` | 17.74:1 |
| Muted text `#4b5563` on `#f9fafb` | 7.23:1 |
| Button text `#ffffff` on `#1d4ed8` | 6.7:1 |
| Abstention text `#7c2d12` on `#fff7ed` | 8.83:1 |
| Error text `#7f1d1d` on `#fef2f2` | 9.16:1 |

All pairs exceed the WCAG 2.1 AA 4.5:1 requirement for normal text. Focus rings
use `#1d4ed8` on the page background (6.41:1 against `#f9fafb`).

- `prefers-reduced-motion: reduce` removes the spinner animation and all
  transitions.
- The layout is single column with a 480px breakpoint; long identifiers wrap.

## States

| State | Rendering |
|---|---|
| Answered | Answer text, stage timings, citation list |
| Abstained | Distinct amber card with the reason code, no citation list, no invented text |
| Error | Distinct red card with the HTTP status, gateway message and request ID |
| Loading | Disabled controls, status line, spinner hidden from assistive technology |

No placeholder answer, sample text or client side generation exists in any
state (FE-04, QRY-07).
