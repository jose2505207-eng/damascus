"""damascus_mcp — MCP server exposing the Damascus agent factory over stdio.

A thin adapter: every mutating operation shells out to the exact CLIs that
``loop.sh`` uses (``python -m damascus.runner`` / ``python -m damascus.improver``)
and every read-only tool parses the committed ``runs/`` artifacts. No runner or
improver logic is duplicated here.

Start it with::

    python -m damascus_mcp
"""

from damascus_mcp.server import mcp

__all__ = ["mcp"]
