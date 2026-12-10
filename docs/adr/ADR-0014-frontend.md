# ADR-0014: Frontend

- Status: Accepted
- Date: 2026-12-10

## Context

FE-01 requires a minimal deployed frontend that calls only the gateway over HTTPS. FE-02 requires no
secrets in the frontend, only public configuration and gateway-issued credentials with rate limiting.
FE-03 requires responsive layout, keyboard access, WCAG 2.1 AA contrast, inline SVG icons, no emoji
and no icon fonts. FE-04 requires citations, per-stage latency, abstention state and error states,
with no placeholder or fabricated answers. FE-05 requires reproducible deployment.

The frontend is an owner extension and is explicitly out of grading scope. That changes the design
pressure: the UI should demonstrate the API contract honestly and cost almost no maintenance time,
rather than become a second product.

SCALE-13 already restricts CORS to a configured origin and requires per-client rate limiting, so the
browser is treated as an untrusted client of a public gateway, not as a privileged component.

## Decision

A minimal Next.js application deployed on Vercel, statically rendered where possible, calling only
the public gateway over HTTPS.

| Concern | Decision |
|---|---|
| Rendering | static shell, client-side fetch to the gateway |
| Secrets | none, only public configuration values |
| Environment | public gateway base URL plus a browser key issued for the frontend |
| Auth | bearer key sent to the gateway, rate limited per client, revocable |
| Scope | three files plus configuration |
| Diagrams and icons | inline SVG only, no emoji, no icon fonts |
| Copy | ASCII punctuation, no em dashes |
| Accessibility | WCAG 2.1 AA contrast, keyboard navigable, visible focus |
| Deployment | documented build command, environment contract, rollback note |

The browser key is public by nature, so it is treated as a rate-limited identifier rather than a
secret. The gateway enforces the per-client limit (ADR-0008) and the key can be rotated without a
frontend rebuild only if it is fetched from configuration rather than compiled in.

The UI renders exactly what the API returns: the answer, the citation list with `doc_id`, `title`,
`page` and `section`, per-stage latency, the `abstained` flag with its reason code, and structured
errors. When the API abstains or errors, the UI shows that state and nothing else. There is no
skeleton answer, no generated placeholder, and no "typical" example text (FE-04, QRY-07).

The three files are the page, a small API client, and a stylesheet or layout. Component libraries are
not pulled in; the styling is plain CSS with a defined contrast-checked palette.

## Alternatives

- Plain static HTML with `fetch`. Smallest possible artefact, no build step and no vendor, but the
  citation list and state table have to be assembled with string templating, which is where subtle
  rendering bugs appear. Rejected for a marginal time saving.
- Server-side proxy on the gateway. Would hide the browser key, but needs a session concept, a second
  route and a second contract, and the gateway already terminates TLS and rate limits. Rejected.
- Server rendering of answers. Would put model output through a server template with no benefit; the
  answer is per-request and personal to the query.
- No frontend. Loses FE-01 to FE-05 and the demo affordance, but grading is unaffected. Kept as the
  fallback if time runs short.
- Hosting the UI as a container behind the same nginx. Removes the vendor, but adds a build, a
  container, and a TLS path for a static bundle that Vercel serves for free. Rejected for core.

## Consequences

Benefits: a public, honest demo surface with almost no code; the UI is a second consumer of the
gateway contract, so contract mistakes surface early; accessibility rules keep the output legible
during the demo and satisfy the repository conventions (SUB-11).

Trade-offs: the browser key is visible to anyone who opens developer tools, so rate limiting and
revocation are the only real controls; CORS pins the production origin, so Vercel preview deployments
are not usable without editing the allowlist; a vendor build sits between the repository and the live
URL, which is a deployment dependency the report should name.

Risks:
- Key abuse through the public page. Mitigation: per-client rate limit at the edge, low quota on the
  browser key, and rotation procedure documented (ADR-0008).
- The UI shows client-measured latency that disagrees with server metrics. Mitigation: display the
  gateway's own per-stage timings, not browser timings (MON-04, QRY-08).
- A gateway CORS or header change breaks the UI silently. Mitigation: an integration test for the
  frontend states and a rehearsal step in `checks.md` (FE-04, SUB-06).
- Accessibility regressions from a late style change. Mitigation: contrast-checked palette and
  keyboard pass recorded in `frontend/README.md` (FE-03).

## Evidence

Requirements: FE-01, FE-02, FE-03, FE-04, FE-05, SUB-02, SCALE-13.
Spec: `docs/spec/requirements.md` (FE block, SUB-02, SUB-06, SUB-11, SCALE-13),
`docs/spec/assumptions.md` (A-08, A-11).
