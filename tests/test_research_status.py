
import pytest

from unittest.mock import AsyncMock, patch

from app.agents.research_graph import synthesize_node
from app.core.enums import ResearchStatus


@pytest.fixture
def research_state():

    return {
        "original_query": "What is Redis caching?",
        "search_query": "Redis caching",
        "context": [
            "Redis is an in-memory data store "
            "commonly used for caching."
        ],
        "sources": ["redis_document.pdf"],
        "is_relevant": True,
        "retry_count": 0,
        "report": "",
        "status": ResearchStatus.PROCESSING.value,
        "db": None,
    }


# TEST 1: Successful research
@pytest.mark.asyncio
async def test_research_completed(research_state):

    with patch(
        "app.agents.research_graph.generate_with_fallback",
        new_callable=AsyncMock,
        return_value="Redis research report"
    ):

        result = await synthesize_node(research_state)

    assert result["status"] == ResearchStatus.COMPLETED.value
    assert result["report"] == "Redis research report"
    assert result["sources"] == ["redis_document.pdf"]


# TEST 2: Both LLMs fail
@pytest.mark.asyncio
async def test_research_partial(research_state):

    with patch(
        "app.agents.research_graph.generate_with_fallback",
        new_callable=AsyncMock,
        return_value=None
    ):

        result = await synthesize_node(research_state)

    assert result["status"] == ResearchStatus.PARTIAL.value
    assert "Research Evidence" in result["report"]
    assert "Redis is an in-memory" in result["report"]
    assert result["sources"] == ["redis_document.pdf"]


# TEST 3: No evidence available
@pytest.mark.asyncio
async def test_research_failed_no_evidence(research_state):

    research_state["context"] = []
    research_state["sources"] = []
    research_state["is_relevant"] = False

    with patch(
        "app.agents.research_graph.generate_with_fallback",
        new_callable=AsyncMock
    ) as llm:

        result = await synthesize_node(research_state)

    assert result["status"] == ResearchStatus.FAILED.value
    assert result["sources"] == []

    llm.assert_not_awaited()


# TEST 4: Irrelevant documents
@pytest.mark.asyncio
async def test_irrelevant_evidence(research_state):

    research_state["is_relevant"] = False

    with patch(
        "app.agents.research_graph.generate_with_fallback",
        new_callable=AsyncMock
    ) as llm:

        result = await synthesize_node(research_state)

    assert result["status"] == ResearchStatus.FAILED.value

    llm.assert_not_awaited()


# TEST 5: Only web evidence available
@pytest.mark.asyncio
async def test_web_only_research(research_state):

    research_state["is_relevant"] = False

    research_state["context"].append(
        "--- LIVE WEB SEARCH RESULTS ---\n"
        "Redis supports caching."
    )

    research_state["sources"].append(
        "https://redis.io"
    )

    with patch(
        "app.agents.research_graph.generate_with_fallback",
        new_callable=AsyncMock,
        return_value="Web research report"
    ):

        result = await synthesize_node(research_state)

    assert result["status"] == ResearchStatus.COMPLETED.value
    assert result["sources"] == ["https://redis.io"]
