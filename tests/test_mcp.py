"""The tools as an MCP client sees them, over FastMCP's in-memory transport."""

from __future__ import annotations

from fastmcp import Client

import server


def _schema(tool):
    # Newer FastMCP renamed inputSchema to input_schema; keep older releases working.
    return getattr(tool, "input_schema", None) or tool.inputSchema


async def test_tools_are_registered():
    async with Client(server.mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    assert set(tools) == {"search_cards", "get_card_price", "compare_graded", "get_listings"}
    assert set(_schema(tools["search_cards"])["properties"]) == {"query", "kind", "limit"}
    assert _schema(tools["search_cards"])["required"] == ["query"]
    assert set(_schema(tools["get_listings"])["properties"]) == {"card_name", "product_id", "language", "condition", "limit"}


async def test_call_search_cards_through_client(guide_cache):
    async with Client(server.mcp) as client:
        result = await client.call_tool("search_cards", {"query": "obsidian flames booster box", "kind": "sealed", "limit": 1})
    assert not result.is_error
    assert "Obsidian Flames Booster Box" in result.data
    assert "trend €155.00" in result.data


async def test_call_compare_graded_without_key_through_client():
    async with Client(server.mcp) as client:
        result = await client.call_tool("compare_graded", {"card_name": "Charizard"})
    assert result.data.startswith("No graded price.")
