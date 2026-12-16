
import sys
import json
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.services.source_service import normalize_search_results
import logging

logger = logging.getLogger(__name__)


async def search_web_via_mcp(query: str, max_results: int = 6) -> dict:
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
          "MCP web search returned %d results",
           len(result.content)
           )

            if result.isError:
                raise RuntimeError(
                    f"MCP web search failed: {result.content}"
                )

            if result.structuredContent is not None:
                data = result.structuredContent

                if "success" in data:
                 return {
                    **data,
                  "results": normalize_search_results(
                   data.get("results", [])
                      ),
                }

                raw_results = data.get("results", data.get("result", []))
            else:
                   raw_results = []

            for block in result.content:
                    if block.type == "text":
                        parsed = json.loads(block.text)

                        if isinstance(parsed, dict):
                            if "success" in parsed:
                                return {
                                    **parsed,
                                    "results":normalize_search_results(
                                        parsed.get("results",[])
                                    ),
                                }

                        elif isinstance(parsed, list):
                            raw_results.extend(parsed)

            results = normalize_search_results(raw_results)

            return {
                "success": True,
                "results": results,
            }
