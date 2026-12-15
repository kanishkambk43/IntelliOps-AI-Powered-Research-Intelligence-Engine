
import asyncio
import logging
import re

import httpx
import pytest
from fastapi import FastAPI

from app.core.logging_config import RequestIDFilter
from app.core.performance import track_node_time
from app.core.request_context import request_id_context
from app.middleware.request_id import RequestIDMiddleware


@pytest.fixture
def test_app():
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/test")
    async def test_endpoint():
        return {"request_id": request_id_context.get()}

    return app


@pytest.mark.asyncio
async def test_request_id_is_generated(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test"
    ) as client:
        response = await client.get("/test")

    assert response.status_code == 200

    request_id = response.headers["X-Request-ID"]

    assert len(request_id) == 12
    assert re.fullmatch(r"[0-9a-f]{12}", request_id)
    assert response.json()["request_id"] == request_id


@pytest.mark.asyncio
async def test_request_ids_are_unique(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test"
    ) as client:
        first = await client.get("/test")
        second = await client.get("/test")

    assert (
        first.headers["X-Request-ID"]
        != second.headers["X-Request-ID"]
    )


def test_request_id_logging_filter():
    token = request_id_context.set("test123abc")

    try:
        record = logging.LogRecord(
            name="intelliops.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        filter_instance = RequestIDFilter()
        assert filter_instance.filter(record) is True

        assert record.request_id == "test123abc"

    finally:
        request_id_context.reset(token)


@pytest.mark.asyncio
async def test_node_performance_success():
    @track_node_time
    async def sample_node(state):
        await asyncio.sleep(0)
        return {"result": "success"}

    result = await sample_node({})

    assert result == {"result": "success"}


@pytest.mark.asyncio
async def test_node_performance_failure():
    @track_node_time
    async def failing_node(state):
        raise ValueError("Test error")

    with pytest.raises(ValueError, match="Test error"):
        await failing_node({})


@pytest.mark.asyncio
async def test_node_performance_cancellation():
    @track_node_time
    async def cancelled_node(state):
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await cancelled_node({})


@pytest.mark.asyncio
async def test_node_duration_logged():
    records = []

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.getLogger("app.core.performance")
    handler = CaptureHandler()

    previous_level = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)

    try:
        @track_node_time
        async def timed_node(state):
            return {"ok": True}

        await timed_node({})

        messages = [record.getMessage() for record in records]

        assert any(
            "node=timed_node" in message
            and "status=completed" in message
            and re.search(r"duration=\d+\.\d+s", message)
            for message in messages
        )

    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)

@pytest.mark.asyncio
async def test_request_logs_have_same_id(test_app):
    records = []

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.getLogger("app.middleware.request_id")
    handler = CaptureHandler()
    handler.addFilter(RequestIDFilter())

    previous_level = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)

    try:
        transport = httpx.ASGITransport(app=test_app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test"
        ) as client:
            response = await client.get("/test")

        request_id = response.headers["X-Request-ID"]

        matching_logs = [
            record
            for record in records
            if record.request_id == request_id
        ]

        assert any(
            "Request started" in record.getMessage()
            for record in matching_logs
        )

        assert any(
            "Request finished" in record.getMessage()
            for record in matching_logs
        )

    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
