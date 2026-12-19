"""Real server processes, driven by an MCP client over stdio."""

import asyncio
import json
import os
import subprocess
import sys
import time

import pytest
from demo_client import connect, run

SERVER = ["-m", "bonterra.server"]
SERVER_WITH_DEBUG_LOGS = [
    "-c",
    "import logging; logging.basicConfig(level=logging.DEBUG); from bonterra.server import main; main()",
]


def start_server(desk, staff_id, command=SERVER):
    """A bare server process, for checks that need to see the raw protocol. Already initialized."""
    env = {
        **os.environ,
        "COMMUNITY_BRIDGE_DB": str(desk.path),
        "COMMUNITY_BRIDGE_USER": staff_id,
        "PYTHONUNBUFFERED": "1",  # otherwise a stray print() can sit in a buffer and go unnoticed
    }
    pipe = subprocess.PIPE
    server = subprocess.Popen(
        [sys.executable, *command], env=env, stdin=pipe, stdout=pipe, stderr=pipe, text=True
    )
    client = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "1"},
    }
    send(server, id=1, method="initialize", params=client)
    assert json.loads(server.stdout.readline())["id"] == 1
    send(server, method="notifications/initialized")
    return server


def send(server, **message):
    print(json.dumps({"jsonrpc": "2.0", **message}), file=server.stdin, flush=True)


def send_call(server, tool, **arguments):
    send(server, id=2, method="tools/call", params={"name": tool, "arguments": arguments})


def test_ac17_ac18_the_300_dollar_story_across_three_server_processes(desk):
    """Each identity is a new server process, so every step also proves the data survived a restart."""
    request, summary = asyncio.run(run(desk.path))
    assert (request["status"], request["amount_cents"]) == ("Paid", 30_000)
    assert [request[f"{step}_by"] for step in ("created", "decided", "paid")] == [
        "harbor-caseworker",
        "harbor-manager",
        "harbor-finance",
    ]
    balances = [summary[f"{name}_cents"] for name in ("allocation", "committed", "paid", "available")]
    assert balances == [1_000_000, 0, 30_000, 970_000]


def test_ac8_competing_server_processes_cannot_overspend(desk):
    """As in real use: every manager's AI client runs its own server process on the same database."""
    transit = "fund-harbor-transit"  # $500.00
    requests = [desk.request("Pending", 20_000, transit) for _ in range(4)]

    async def race():
        ready = asyncio.Barrier(len(requests))

        async def approve(request_id):
            async with connect(desk.path, "harbor-manager") as manager:
                await ready.wait()
                result = await manager.call_tool("approve_assistance_request", {"request_id": request_id})
                return result.content[0].text.split(":")[0] if result.isError else "Approved"

        return await asyncio.gather(*map(approve, requests))

    assert sorted(asyncio.run(race())) == ["Approved"] * 2 + ["INSUFFICIENT_FUNDS"] * 2
    assert desk.balance(transit) == (40_000, 0, 10_000)


@pytest.mark.parametrize("command", [SERVER, SERVER_WITH_DEBUG_LOGS], ids=["normal", "debug-logs"])
def test_ac15_logs_go_to_stderr_and_stdout_carries_only_the_protocol(desk, command):
    desk.manager.db.execute("DROP VIEW fund_summary")  # makes the server log an unexpected error
    with start_server(desk, "harbor-manager", command) as server:
        send_call(server, "list_funds")
        reply = json.loads(server.stdout.readline())  # a log line would not parse
        rest, logs = server.communicate(timeout=30)
    assert (reply["id"], rest) == (2, "")
    assert "INTERNAL_ERROR" in reply["result"]["content"][0]["text"]
    assert "Traceback" in logs and "fund_summary" in logs
    assert ("DEBUG" in logs) == (command is SERVER_WITH_DEBUG_LOGS)


@pytest.mark.parametrize(
    ("before", "staff_id", "tool", "after", "balance"),
    [
        ("Pending", "harbor-manager", "approve_assistance_request", "Approved", (30_000, 0, 970_000)),
        ("Approved", "harbor-finance", "record_payment", "Paid", (0, 30_000, 970_000)),
    ],
)
def test_ac21_retry_after_a_lost_response_has_no_second_effect(desk, before, staff_id, tool, after, balance):
    """The server saves the change, then dies before the client reads the answer."""
    request_id = desk.request(before)
    with start_server(desk, staff_id) as server:
        send_call(server, tool, request_id=request_id)
        deadline = time.monotonic() + 20
        while desk.rows()[0]["status"] != after and time.monotonic() < deadline:
            time.sleep(0.02)
        server.kill()
    assert desk.balance() == balance

    async def retry():
        async with connect(desk.path, staff_id) as session:
            return await session.call_tool(tool, {"request_id": request_id})

    answer = asyncio.run(retry())
    assert answer.isError and answer.content[0].text.endswith(f"This request is {after}.")
    assert desk.balance() == balance


@pytest.mark.parametrize(
    "purpose", ['Loyer de mai \U0001f3e0 \u5bb6\u8cc3 "urgent"', "x" * 200], ids=["unicode", "longest"]
)
def test_ac17_text_survives_stdio_and_a_server_restart(desk, purpose):
    async def use(staff_id, tool, **arguments):
        async with connect(desk.path, staff_id) as session:
            return (await session.call_tool(tool, arguments)).structuredContent

    request = {"participant_id": "part-harbor-1", "fund_id": "fund-harbor-rent", "amount_cents": 100}
    created = asyncio.run(use("harbor-caseworker", "create_assistance_request", purpose=purpose, **request))
    read_back = asyncio.run(use("harbor-finance", "get_assistance_request", request_id=created["id"]))
    assert created["purpose"] == read_back["purpose"] == purpose


def test_ac12_client_gets_an_error_not_a_hang_when_the_server_will_not_start(desk):
    async def try_to_connect():
        async with asyncio.timeout(20), connect(desk.path, "nobody"):
            pass

    with pytest.raises(BaseExceptionGroup) as failure:
        asyncio.run(try_to_connect())
    assert "Connection closed" in repr(failure.value)
