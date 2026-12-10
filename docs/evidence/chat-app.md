# Chat app evidence

Date: 2026-12-10. Public URL: `https://bankrag-frontend.vercel.app`, a full-site rewrite proxy to
`https://15.206.148.100.nip.io`.

## What was tested

A scripted flow ran against the Vercel URL, not just the EC2 origin:

| Step | Result |
|---|---|
| `GET /login` | 200 |
| Signup `chat-test-...@bankragtest.com` | 201 |
| Session lookup after signup | 200, user present |
| Create chat | 201 |
| Send question | 200, 5 citations |
| List chats | 200, 1 chat |
| Rename chat | 200 |
| Reload chat | 200, 2 messages |
| Change password with current password | 200 |
| Logout | 200 |
| Session lookup after logout | 200, user null |
| Guest query without a cookie | 200, 5 citations, not abstained |

The same script passed against the EC2 origin first, then against the Vercel proxy, which confirms
that session cookies survive the rewrite and remain first-party.

## Shape

| Piece | Where |
|---|---|
| Next.js server, API routes | EC2 container `frontend`, port 3000 internal |
| Postgres 16 | EC2 container `postgres`, private network, volume `chat_data` |
| nginx | `/` to the app, `/v1/` and `/health` to the gateway, `/grafana/` to Grafana |
| Vercel | rewrite only, no build output |
| Guest chats | localStorage `bankrag.guest.chats.v1`, URL `/c/<uuid>` |

## Accounts

Email and password only. bcrypt hashes, 30-day session tokens stored as SHA-256 hashes, httpOnly
SameSite=Lax cookie. Disposable email domains rejected by a deny list. Password change needs the
current password. No email verification and no email reset, per owner decision.

## Caveats

| Caveat | Effect |
|---|---|
| The Vercel rewrite target contains the instance IP | attach an Elastic IP or the URL breaks on stop and start |
| Vercel buffers responses | no token streaming; replies are whole JSON |
| Guest history is browser-local | clearing storage deletes it; no merge into an account |
| Signup has no rate limit | account creation can be spammed; the gateway limit covers answers only |
| No email verification | an address can be registered without owning it |
| Mock model is active | Groq daily token cap was exhausted; answers are deterministic mock text until reset |
