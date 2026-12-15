
from unittest.mock import AsyncMock

import httpx
import pytest

from app.main import app
from app.db.session import get_db



def get_health_path():
    """
    Find the health endpoint using FastAPI's OpenAPI schema.
    This supports included routers.
    """

    paths = [
        path
        for path, operations in app.openapi()["paths"].items()
        if path.rstrip("/").endswith("/health")
        and "get" in operations
    ]

    assert len(paths) == 1, (
        f"Expected one health endpoint, found: {paths}. "
        f"Available API paths: {list(app.openapi()['paths'])}"
    )

    return paths[0]



@pytest.mark.asyncio
async def test_health_when_database_connected():
    mock_db = AsyncMock()
    mock_db.execute.return_value = None

    async def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test"
        ) as client:
            response = await client.get(get_health_path())

        assert response.status_code == 200

        data = response.json()

        assert data["status"] == "healthy"
        assert data["database"] == "connected"

        mock_db.execute.assert_awaited_once()

    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_health_when_database_disconnected():
    mock_db = AsyncMock()
    mock_db.execute.side_effect = ConnectionError(
        "Database unavailable"
    )

    async def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test"
        ) as client:
            response = await client.get(get_health_path())

        # Current API behavior: HTTP 200 with degraded status.
        assert response.status_code == 200

        data = response.json()

        assert data["status"] == "degraded"
        assert data["database"] == "disconnected"

    finally:
        app.dependency_overrides.pop(get_db, None)
