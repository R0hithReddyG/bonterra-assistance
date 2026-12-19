"""Real server processes, driven by an MCP client over stdio."""

import asyncio
import json
import os
import subprocess
import sys

from demo_client import connect, run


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


def test_ac15_logs_go_to_stderr_and_stdout_carries_only_the_protocol(desk):
    desk.manager.db.execute("DROP VIEW fund_summary")  # makes the server log an unexpected error
    start = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
    messages = [
        {"id": 1, "method": "initialize", "params": start},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/call", "params": {"name": "list_funds", "arguments": {}}},
    ]
    env = {
        **os.environ,
        "COMMUNITY_BRIDGE_DB": str(desk.path),
        "COMMUNITY_BRIDGE_USER": "harbor-manager",
        "PYTHONUNBUFFERED": "1",  # otherwise a stray print() can sit in a buffer and go unnoticed
    }
    pipe = subprocess.PIPE
    with subprocess.Popen(
        [sys.executable, "-m", "bonterra.server"], env=env, stdin=pipe, stdout=pipe, stderr=pipe, text=True
    ) as server:
        for message in messages:
            print(json.dumps({"jsonrpc": "2.0", **message}), file=server.stdin, flush=True)
        replies = [json.loads(server.stdout.readline()) for _ in range(2)]  # a log line would not parse
        rest, logs = server.communicate(timeout=30)
    assert [reply["id"] for reply in replies] == [1, 2] and rest == ""
    assert "INTERNAL_ERROR" in replies[1]["result"]["content"][0]["text"]
    assert "Traceback" in logs and "fund_summary" in logs
