"""MCP server over stdio. Registers the Service methods as tools and gives every failure an error code.

stdout carries the MCP protocol, so logs and startup messages go to stderr.
"""

import logging
import os
import sqlite3
import sys

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import ValidationError

from bonterra.database import DB_PATH
from bonterra.service import Service, ServiceError

log = logging.getLogger(__name__)


class Server(FastMCP):
    async def call_tool(self, name, arguments):
        """The one place failures become '<CODE>: <message>', so no tool can leak an internal error."""
        try:
            return await super().call_tool(name, arguments)
        except ToolError as error:
            cause = error.__cause__
            if isinstance(cause, ServiceError):
                message = str(cause)
            elif cause is None:  # the SDK's own "Unknown tool"
                message = f"INVALID_INPUT: {error}"
            elif isinstance(cause, ValidationError) and cause.title == f"{name}Arguments":
                problem = cause.errors()[0]
                message = f"INVALID_INPUT: {'.'.join(map(str, problem['loc']))}: {problem['msg']}"
            else:  # includes a result that does not match the output schema
                log.error("%s failed", name, exc_info=cause)
                message = "INTERNAL_ERROR: the server could not complete this call."
        raise ToolError(message)


def build_server(service: Service) -> Server:
    server = Server("community-bridge", log_level="WARNING")
    reads = (
        service.list_participants,
        service.list_funds,
        service.get_funding_summary,
        service.list_assistance_requests,
        service.get_assistance_request,
        service.list_activity,
    )
    writes = (
        service.create_assistance_request,
        service.approve_assistance_request,
        service.reject_assistance_request,
        service.record_payment,
    )
    for tool in reads + writes:
        server.add_tool(tool, annotations=ToolAnnotations(readOnlyHint=tool in reads))
    return server


def main() -> None:
    try:
        service = Service(DB_PATH, os.environ.get("COMMUNITY_BRIDGE_USER"))
        staff = service.authorize()
    except sqlite3.Error as error:
        sys.exit(f"Cannot use the database at {DB_PATH} ({error}). Run: python scripts/reset_database.py")
    except ServiceError as error:
        sys.exit(str(error))
    print(f"community-bridge started as {staff['id']} ({staff['role']})", file=sys.stderr)
    build_server(service).run()


if __name__ == "__main__":
    main()
