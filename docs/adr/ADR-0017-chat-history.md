# ADR-0017: Chat sessions, accounts and persistence

- Status: Accepted
- Date: 2026-12-10

## Context

The frontend was a single static page: ask one question, render one answer. Users asked for a
ChatGPT-style experience with parallel chats, a unique URL per chat, guest use without an account,
and permanent history for signed-in users. A static export has no server, no database and no place
for identity. The public UI is on `vercel.app` while the API and stack run on EC2, so browser
cookies would be third-party if the UI stayed on Vercel and the auth API stayed on the EC2 host.

Constraints: no managed database on Vercel, the database must live in the AWS stack, the live host
has 8 GiB RAM and already runs 16 containers, and the frontend login must not depend on email
verification.

## Decision

1. Run Next.js in server mode in a container on EC2, with Postgres 16 in the same compose project.
   nginx routes `/` and `/api/` to the app, `/v1/` and `/health` to the gateway, `/grafana/` to
   Grafana.
2. Accounts are email plus password. Passwords are bcrypt hashes. Sessions are random 32-byte
   tokens stored as SHA-256 hashes, delivered in an httpOnly, SameSite=Lax cookie. Signup rejects a
   deny list of disposable email domains. Password change requires the current password; there is
   no email verification and no email reset.
3. Signed-in chats live in Postgres: `users`, `sessions`, `chats`, `messages`, with messages holding
   answer citations as jsonb. Every chat has a `/c/<uuid>` URL, so tabs and links are parallel.
4. Guests get chats in `localStorage` keyed by the same URL id. No account is needed. Guest chats
   are not merged into an account on login.
5. The Vercel project stops building Next and becomes a full-site rewrite proxy to
   `https://15.206.148.100.nip.io`. The browser stays on the Vercel origin, so cookies remain
   first-party and the database stays private on EC2.
6. The gateway is called from the Next server, not the browser, so `GATEWAY_API_KEY` is no longer
   shipped in a `NEXT_PUBLIC_` variable.

## Alternatives

| Option | Why not |
|---|---|
| Vercel UI + EC2 API with Bearer tokens in browser storage | Tokens are readable by any script, and the CORS/session surface doubles |
| Vercel UI + managed Postgres (Neon, Supabase) | Adds an external database account, excluded by the owner |
| Static export with localStorage only | No permanent cross-device history, no accounts, no server-side secret |
| Custom domain on EC2, no Vercel | Cleaner, but the owner wants the existing Vercel URL now |

## Consequences

- Vercel buffers responses, so token streaming is not reliable through the proxy. Replies are
  whole-response JSON.
- Every request takes a second network hop through Vercel.
- Postgres adds one container and a volume. It fits the 8 GiB host but leaves less headroom for the
  observability stack.
- Guest history is per browser and is lost when storage is cleared. This is stated in the UI.
- The disposable-domain list is a deny list, not proof of a real mailbox. Anyone determined can use
  a domain not on the list.
- Signup has no rate limit yet. The gateway rate limit covers answers, not account creation.

## Evidence

- `frontend/lib/auth.ts`, `frontend/lib/db.ts`, `frontend/lib/chat.ts`
- `frontend/app/api/auth/*`, `frontend/app/api/chats/*`, `frontend/app/api/query`
- `frontend/app/c/[id]/ChatClient.tsx`
- `docker-compose.yml` services `postgres` and `frontend`
- `infra/nginx/nginx.tls.conf.template`
- `frontend/vercel.json`
