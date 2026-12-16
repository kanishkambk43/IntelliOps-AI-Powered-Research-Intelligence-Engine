
import sys
import json
import logging

from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.services.source_service import (
    normalize_search_results,
    deduplicate_sources,
)


logger = logging.getLogger(__name__)


def _prepare_results(raw_results: list) -> list:
    """
    Normalize and deduplicate MCP search results.
    """

    normalized = normalize_search_results(raw_results)
    unique_results = deduplicate_sources(normalized)

    logger.info(
        "MCP source processing: received=%d unique=%d",
        len(normalized),
        len(unique_results),
    )

    return unique_results


async def search_web_via_mcp(
    query: str,
    max_results: int = 6,
) -> dict:
    """
    Search the web using the MCP server.

    Supports structured and JSON text responses.
    All results are normalized and deduplicated.
    """

    logger.info("Starting MCP web search request")

    project_root = Path(__file__).resolve().parents[2]
    server_path = project_root / "app" / "mcp" / "server.py"

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(server_path)],
        cwd=str(project_root),
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:

            await session.initialize()

            result = await session.call_tool(
                "search_web",
                arguments={
                    "query": query,
                    "max_results": max_results,
                },
            )

            logger.info(
                "MCP web search returned %d content blocks",
                len(result.content),
            )

            if result.isError:
                raise RuntimeError(
                    f"MCP web search failed: {result.content}"
                )

            # Case 1: MCP returns structured content.
            data = result.structuredContent

            if isinstance(data, dict):

                if "success" in data:
                    return {
                        **data,
                        "results": _prepare_results(
                            data.get("results", [])
                        ),
                    }

                raw_results = data.get(
                    "results",
                    data.get("result", []),
                )

                if isinstance(raw_results, dict):
                    raw_results = [raw_results]

                return {
                    "success": True,
                    "results": _prepare_results(raw_results),
                }

            if isinstance(data, list):
                return {
                    "success": True,
                    "results": _prepare_results(data),
                }

            # Case 2: MCP returns JSON text blocks.
            raw_results = []

            for block in result.content:

                if block.type != "text":
                    continue

                try:
                    parsed = json.loads(block.text)

                except (json.JSONDecodeError, TypeError):
                    logger.warning(
                        "Skipping non-JSON MCP text response"
                    )
                    continue

                if isinstance(parsed, dict):

                    if "success" in parsed:
                        return {
                            **parsed,
                            "results": _prepare_results(
                                parsed.get("results", [])
                            ),
                        }

                    if "results" in parsed:
                        items = parsed["results"]

                        if isinstance(items, list):
                            raw_results.extend(items)

                    elif "result" in parsed:
                        items = parsed["result"]

                        if isinstance(items, list):
                            raw_results.extend(items)

                    else:
                        raw_results.append(parsed)

                elif isinstance(parsed, list):
                    raw_results.extend(parsed)

            # Case 3: Return collected text results.
            results = _prepare_results(raw_results)

            return {
                "success": True,
                "results": results,
            }
