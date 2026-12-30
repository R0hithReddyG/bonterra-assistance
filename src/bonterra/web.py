"""The web app's server: sign-in, the page's files, and the MCP tools over HTTP.

It holds no business rules. A signed-in person's calls go through the same Server.call_tool as an AI client's.
"""

import asyncio
import hashlib
import hmac
import json
import secrets
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from mcp.server.fastmcp.exceptions import ToolError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from bonterra.database import DB_PATH, connect
from bonterra.server import build_server
from bonterra.service import Service

COOKIE = "bridge_session"
SESSION_SECONDS = 8 * 60 * 60
MAX_BODY = 64 * 1024
MAX_FAILURES, LOCKOUT_SECONDS = 5, 60
STATUS = {
    "INVALID_INPUT": 422,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "INVALID_STATE": 409,
    "INSUFFICIENT_FUNDS": 409,
    "INTERNAL_ERROR": 500,
}
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-cache",
}

# shortcut: failures are counted in this process, move them to the database before running several.
failures: dict[str, list[float]] = {}


def refusal(message: str) -> JSONResponse:
    code, _, text = message.partition(": ")
    return JSONResponse({"code": code, "message": text}, STATUS[code])


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_matches(password: str, stored: str | None) -> bool:
    """Do the same work for an unknown ID, so the time taken does not reveal which IDs exist."""
    salt, _, expected = (stored or f"{'00' * 16}$").partition("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(actual, expected)


def start_session(staff_id: str, password: str) -> str | None:
    """Return a new session token, or None if the password is wrong."""
    with closing(connect(DB_PATH)) as db:
        login = db.execute("SELECT password_hash FROM logins WHERE staff_id = ?", (staff_id,)).fetchone()
        if not password_matches(password, login and login["password_hash"]):
            return None
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (time.time(),))
        db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)",
            (token_hash(token), staff_id, int(time.time()) + SESSION_SECONDS),
        )
        return token


def signed_in(token: str | None) -> dict | None:
    with closing(connect(DB_PATH)) as db:
        return db.execute(
            "SELECT staff.id, staff.name, role, nonprofit_id, nonprofits.name AS nonprofit"
            " FROM sessions JOIN staff ON staff.id = staff_id JOIN nonprofits ON nonprofits.id = nonprofit_id"
            " WHERE token_hash = ? AND expires_at > ?",
            (token_hash(token or ""), time.time()),
        ).fetchone()


async def sign_in(request: Request) -> Response:
    body = await request.json()
    staff_id, password = body.get("staff_id"), body.get("password")
    if not (isinstance(staff_id, str) and isinstance(password, str)):
        return refusal("INVALID_INPUT: a staff ID and password are needed.")
    recent = [at for at in failures.get(staff_id, []) if at > time.monotonic() - LOCKOUT_SECONDS]
    if len(recent) >= MAX_FAILURES:
        return refusal("UNAUTHENTICATED: too many tries. Wait a minute, then try again.")
    token = await run_in_threadpool(start_session, staff_id, password)
    if not token:
        failures[staff_id] = [*recent, time.monotonic()]
        return refusal("UNAUTHENTICATED: that staff ID and password do not match.")
    failures.pop(staff_id, None)
    response = JSONResponse({})
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return response


def sign_out(request: Request) -> Response:
    with closing(connect(DB_PATH)) as db:
        db.execute(
            "DELETE FROM sessions WHERE token_hash = ?", (token_hash(request.cookies.get(COOKIE, "")),)
        )
    response = JSONResponse({})
    response.delete_cookie(COOKIE)
    return response


def me(request: Request) -> Response:
    """Who is signed in, with the names of their colleagues, so the page can show names instead of IDs."""
    person = signed_in(request.cookies.get(COOKIE))
    if not person:
        return refusal("UNAUTHENTICATED: please sign in.")
    with closing(connect(DB_PATH)) as db:
        staff = db.execute("SELECT id, name FROM staff WHERE nonprofit_id = ?", (person.pop("nonprofit_id"),))
        return JSONResponse({**person, "colleagues": {row["id"]: row["name"] for row in staff}})


def run_tool(staff_id: str, tool: str, arguments: dict) -> Response:
    service = Service(DB_PATH, staff_id)
    try:
        _, result = asyncio.run(build_server(service).call_tool(tool, arguments))
        return JSONResponse(result)
    except ToolError as error:
        return refusal(str(error))
    finally:
        service.db.close()


async def call_tool(request: Request) -> Response:
    person = await run_in_threadpool(signed_in, request.cookies.get(COOKIE))
    if not person:
        return refusal("UNAUTHENTICATED: please sign in.")
    return await run_in_threadpool(run_tool, person["id"], request.path_params["tool"], await request.json())


class Guard:
    """Refuse posts from other web sites, oversized or malformed bodies, and add the security headers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                extra = [(name.lower().encode(), value.encode()) for name, value in HEADERS.items()]
                message["headers"] = [*message["headers"], *extra]
            await send(message)

        request = Request(scope, receive)
        problem = await self.problem(request) if request.method == "POST" else None
        if problem:
            return await problem(scope, receive, send_with_headers)
        if request.method == "POST":
            body = await request.body()

            async def receive_again():
                return {"type": "http.request", "body": body}

            return await self.app(scope, receive_again, send_with_headers)
        return await self.app(scope, receive, send_with_headers)

    async def problem(self, request: Request) -> Response | None:
        if urlsplit(request.headers.get("origin", "")).netloc != request.headers.get("host"):
            return refusal("FORBIDDEN: this did not come from the app's own page.")
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > MAX_BODY:
            return refusal("INVALID_INPUT: the message is too large.")
        try:
            valid = isinstance(json.loads(await request.body()), dict)
        except ValueError:
            valid = False
        return None if valid else refusal("INVALID_INPUT: the message is not a JSON object.")


app = Starlette(
    routes=[
        Route("/api/sign-in", sign_in, methods=["POST"]),
        Route("/api/sign-out", sign_out, methods=["POST"]),
        Route("/api/me", me),
        Route("/api/tools/{tool}", call_tool, methods=["POST"]),
        Mount("/", StaticFiles(directory=Path(__file__).with_name("web_app"), html=True)),
    ],
    middleware=[Middleware(Guard)],
)


def main() -> None:
    try:
        with closing(connect(DB_PATH)) as db:
            db.execute("SELECT 1 FROM sessions")
    except sqlite3.Error as error:
        sys.exit(
            f"Cannot use the database at {DB_PATH} ({error}).\n"
            "New here? Run: python scripts/reset_database.py\n"
            "Upgrading? Run: python scripts/upgrade_database.py, which keeps your records."
        )
    print("Community Bridge is at http://127.0.0.1:8750 (Ctrl+C to stop)", file=sys.stderr)
    uvicorn.run(app, host="127.0.0.1", port=8750, log_level="warning")


if __name__ == "__main__":
    main()
