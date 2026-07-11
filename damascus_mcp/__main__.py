"""Entry point: ``python -m damascus_mcp`` starts the stdio MCP server."""

from damascus_mcp.server import mcp


def main() -> None:
    mcp.run()  # stdio transport (default)


if __name__ == "__main__":
    main()
