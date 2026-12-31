"""End-to-end check for accounts, sessions and saved chats.

Runs against the public URL, including the Vercel proxy, because cookies must survive
the rewrite. It creates a throwaway account on the domain bankragtest.com, exercises
signup, session, chat create/send/list/rename/reload, password change, logout and a
guest query, then prints one line per step. Delete the test rows afterwards:

    DELETE FROM users WHERE email LIKE 'chat-test-%@bankragtest.com';

Usage:
    python scripts/test_chat_flow.py https://bankrag-frontend.vercel.app
"""

from __future__ import annotations

import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "https://bankrag-frontend.vercel.app"
EMAIL = f"chat-test-{int(time.time())}@bankragtest.com"
PASSWORD = "Test-password-123"
QUESTION = "What length of PIN does a customer create when registering for a Konnect BB Account?"


def opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(client, method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with client.open(request, timeout=120) as response:
            body = response.read()
            try:
                return response.status, json.loads(body) if body else {}
            except json.JSONDecodeError:
                return response.status, {"html": True}
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body[:200].decode(errors="replace")}


def main() -> int:
    client = opener()
    print("login_page", call(client, "GET", "/login")[0])
    status, body = call(client, "POST", "/api/auth/signup", {"email": EMAIL, "password": PASSWORD})
    print("signup", status, body.get("user", {}).get("email"))
    status, body = call(client, "GET", "/api/auth/me")
    print("me_after_signup", status, bool(body.get("user")))

    status, body = call(client, "POST", "/api/chats", {})
    chat_id = body.get("chat", {}).get("id")
    print("create_chat", status, bool(chat_id))

    status, body = call(client, "POST", f"/api/chats/{chat_id}/messages", {"question": QUESTION})
    assistant = body.get("assistant_message") or {}
    print("send", status, "citations", len(assistant.get("citations") or []), "timings", bool(assistant.get("timings")))

    status, body = call(client, "GET", "/api/chats")
    print("list_chats", status, len(body.get("chats") or []))
    status, body = call(client, "PATCH", f"/api/chats/{chat_id}", {"title": "Renamed by test"})
    print("rename", status, body.get("chat", {}).get("title"))
    status, body = call(client, "GET", f"/api/chats/{chat_id}")
    print("reload_chat", status, len(body.get("chat", {}).get("messages") or []))

    status, _ = call(client, "POST", "/api/auth/password", {"current_password": PASSWORD, "new_password": "Test-password-456"})
    print("change_password", status)
    print("logout", call(client, "POST", "/api/auth/logout")[0])
    print("me_after_logout", call(client, "GET", "/api/auth/me")[0], call(client, "GET", "/api/auth/me")[1].get("user"))

    guest = opener()
    status, body = call(guest, "POST", "/api/query", {"question": QUESTION})
    print("guest_query", status, "abstained", body.get("abstained"), "citations", len(body.get("citations") or []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
