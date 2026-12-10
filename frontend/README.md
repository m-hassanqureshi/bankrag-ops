# Frontend

Next.js 14 chat UI for the RAG gateway. Runs in server mode on the EC2 host, with Postgres for
accounts and saved chats. Covers FE-01 to FE-05 and ADR-0017.

## Routes

| Route | Purpose |
|---|---|
| `/` | New chat. The browser rewrites the path to `/c/<uuid>` without a server redirect |
| `/c/<uuid>` | One chat. Signed-in chats load from Postgres, guest chats from localStorage |
| `/login`, `/signup` | Email and password accounts |
| `/profile` | Email, join date, and password change with the current password |
| `/api/auth/*` | Signup, login, logout, session lookup, password change |
| `/api/chats/*` | List, create, load, rename, delete chats; append messages |
| `/api/query` | Guest-only answer call, proxied through the Next server to the gateway |

## Accounts and sessions

- Passwords are bcrypt hashes. Sessions are random 32-byte tokens stored as SHA-256 hashes in
  Postgres, delivered in an httpOnly, SameSite=Lax cookie valid for 30 days.
- Signup rejects a deny list of disposable email domains. There is no email verification and no
  email reset, by owner decision. Password change requires the current password.
- The gateway key is read on the server from `GATEWAY_API_KEY`; it is never shipped to the browser.

## Guest mode

A guest gets a real `/c/<uuid>` URL and a full chat, stored under `bankrag.guest.chats.v1` in
localStorage. Nothing about a guest is sent to Postgres. Guest chats are not merged into an account
on login. Clearing browser storage deletes them.

## Environment contract

| Variable | Where | Meaning |
|---|---|---|
| `DATABASE_URL` | server | Postgres connection string, for example `postgres://ragchat:...@postgres:5432/ragchat` |
| `GATEWAY_URL` | server | Gateway base URL, default `http://gateway:8080` |
| `GATEWAY_API_KEY` | server | Key used by the Next server when calling the gateway |
| `GATEWAY_TIMEOUT_MS` | server | Upstream timeout, default 60000 |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | compose | Consumed by the Postgres container and composed into `DATABASE_URL` |

`NEXT_PUBLIC_GATEWAY_*` variables from the old static frontend are no longer used.

## Build and run

Local build:

```bash
cd frontend
npm install --no-audit --no-fund
npm run build
```

Container, from the repository root:

```bash
docker compose -f docker-compose.yml -f docker-compose.tls.yml up -d --build postgres frontend
```

The app listens on 3000 inside the network and `127.0.0.1:3001` on the host. nginx serves it at `/`
and routes `/v1/` to the gateway.

## Deployment shape

| Piece | Where |
|---|---|
| Next.js app and Postgres | EC2, in the compose project |
| Public app URL | `https://bankrag-frontend.vercel.app`, a full-site rewrite proxy to the EC2 host |
| TLS and certificate | nginx and Let's Encrypt on EC2 |

The Vercel project builds nothing. `frontend/vercel.json` sets `framework: null`, an `echo` build
command and a catch-all rewrite. The browser stays on the Vercel origin, so session cookies remain
first-party. Responses are whole JSON; Vercel buffering makes token streaming unreliable through
the proxy.

The rewrite destination contains the instance IP. Attach an Elastic IP before relying on the URL;
if the address changes, update `vercel.json` and redeploy the proxy.

## Database schema

Created on first query by `lib/db.ts`:

| Table | Columns |
|---|---|
| `users` | id, email unique, password_hash, created_at |
| `sessions` | id, user_id, token_hash, expires_at, created_at |
| `chats` | id, user_id, title, created_at, updated_at |
| `messages` | id, chat_id, role, content, citations jsonb, created_at |

## Security notes

- Chat and auth endpoints are POST with SameSite=Lax cookies, which blocks cross-site form posts.
- Signup has no rate limit yet. The gateway rate limit covers answers, not account creation.
- The disposable-domain check is a deny list, not proof of a real mailbox.
- There is no email verification, so anyone can register an address they do not own. This was an
  explicit owner decision.

## Accessibility

- Labels on inputs, visible focus rings, keyboard send with Enter and newline with Shift+Enter.
- Sidebar is a labelled navigation region; the mobile scrim closes it.
- Error text uses `role="alert"`; motion is disabled under `prefers-reduced-motion`.
