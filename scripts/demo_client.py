"""MCP client demonstration: one request from submission to payment, as three staff members.

Each identity gets its own server process over stdio. Uses a throwaway database.
"""

import asyncio
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from bonterra.database import reset


@asynccontextmanager
async def connect(database: Path, staff_id: str):
    """Start a server process as one staff member and connect to it."""
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "bonterra.server"],
        env={"COMMUNITY_BRIDGE_DB": str(database), "COMMUNITY_BRIDGE_USER": staff_id},
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        yield session


async def call(session: ClientSession, tool: str, **arguments) -> dict:
    """Call a tool, print the exchange, and return its structured result."""
    result = await session.call_tool(tool, arguments)
    if result.isError:
        raise RuntimeError(result.content[0].text)
    print(f"\n{tool}({', '.join(f'{key}={value!r}' for key, value in arguments.items())})")
    rows = result.structuredContent.get("result", [result.structuredContent])
    for row in rows:
        print("  " + ", ".join(f"{key}={value}" for key, value in row.items() if value is not None))
    if not rows:
        print("  (none)")
    return result.structuredContent


async def run(database: Path) -> tuple[dict, dict]:
    """Tell the $300 story. Returns the final request and the final fund summary."""
    print("=== Case worker ===")
    async with connect(database, "harbor-caseworker") as worker:
        print("Tools:", ", ".join(tool.name for tool in (await worker.list_tools()).tools))
        participant = (await call(worker, "list_participants"))["result"][0]["id"]
        fund = (await call(worker, "list_funds"))["result"][0]["fund_id"]
        request = await call(
            worker,
            "create_assistance_request",
            participant_id=participant,
            fund_id=fund,
            purpose="May rent",
            amount_cents=30_000,
        )

    print("\n=== Program manager ===")
    async with connect(database, "harbor-manager") as manager:
        await call(manager, "approve_assistance_request", request_id=request["id"])
        await call(manager, "get_funding_summary", fund_id=fund)

    print("\n=== Finance ===")
    async with connect(database, "harbor-finance") as finance:
        await call(finance, "record_payment", request_id=request["id"])
        final = await call(finance, "get_assistance_request", request_id=request["id"])
        return final, await call(finance, "get_funding_summary", fund_id=fund)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "demo.db"
        reset(path)
        request, summary = asyncio.run(run(path))
    print("\nFinal status:", request["status"])
    for name in ("allocation", "committed", "paid", "available"):
        dollars, cents = divmod(summary[f"{name}_cents"], 100)
        print(f"{name:>11}: ${dollars:,}.{cents:02}")
