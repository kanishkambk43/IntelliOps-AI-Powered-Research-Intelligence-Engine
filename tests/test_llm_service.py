#Automated fault tolerance testing
import asyncio
import pytest

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from google.genai import errors
from app.core.circuit_breaker import CircuitBreaker
from app.services import llm_service

@pytest.fixture(autouse=True)
def reset_circuit_breaker(monkeypatch):

    monkeypatch.setattr(
        llm_service,
        "gemini_circuit",
        CircuitBreaker(
            failure_threshold=2,
            recovery_timeout=60
        )
    )
# Prepare a fake Gemini client
@pytest.fixture
def gemini_mock(monkeypatch):

    monkeypatch.setattr(
        llm_service.settings,
        "GEMINI_API_KEY",
        "fake-test-key"
    )

    with patch.object(llm_service.genai, "Client") as client:

        async_client = client.return_value.aio
        session = async_client.__aenter__.return_value

        generate = AsyncMock()
        session.models.generate_content = generate

        yield generate


# Simulate a Gemini 503 error
def server_unavailable():

    return errors.ServerError(
        503,
        {
            "error": {
                "code": 503,
                "message": "Service unavailable",
                "status": "UNAVAILABLE"
            }
        }
    )


# TEST 1: Gemini succeeds
@pytest.mark.asyncio
async def test_gemini_success(gemini_mock):

    gemini_mock.return_value = SimpleNamespace(
        text="Gemini research report"
    )

    with patch.object(
        llm_service, "call_groq",
        new_callable=AsyncMock
    ) as groq:

        result = await llm_service.generate_with_fallback(
            "Test question"
        )

    assert result == "Gemini research report"
    assert gemini_mock.await_count == 1
    groq.assert_not_awaited()


# TEST 2: Gemini fails once and recovers
@pytest.mark.asyncio
async def test_gemini_retry_success(gemini_mock):

    gemini_mock.side_effect = [
        server_unavailable(),
        SimpleNamespace(text="Recovered Gemini report")
    ]

    with patch.object(
        llm_service.asyncio, "sleep",
        new_callable=AsyncMock
    ) as sleep:

        result = await llm_service.call_gemini(
            "Test question",
            max_attempts=2
        )

    assert result == "Recovered Gemini report"
    assert gemini_mock.await_count == 2
    sleep.assert_awaited_once_with(1)


# TEST 3: Gemini repeatedly fails
@pytest.mark.asyncio
async def test_gemini_503_groq_fallback(gemini_mock):

    gemini_mock.side_effect = server_unavailable()

    with patch.object(
        llm_service.asyncio, "sleep",
        new_callable=AsyncMock
    ), patch.object(
        llm_service, "call_groq",
        new_callable=AsyncMock,
        return_value="Groq research report"
    ) as groq:

        result = await llm_service.generate_with_fallback(
            "Test question"
        )

    assert result == "Groq research report"
    assert gemini_mock.await_count == 2
    groq.assert_awaited_once()


# TEST 4: Gemini times out
@pytest.mark.asyncio
async def test_gemini_timeout(gemini_mock):

    gemini_mock.side_effect = asyncio.TimeoutError()

    with patch.object(
        llm_service, "call_groq",
        new_callable=AsyncMock,
        return_value="Groq timeout recovery"
    ):

        result = await llm_service.generate_with_fallback(
            "Test question",
            max_attempts=1
        )

    assert result == "Groq timeout recovery"
    assert gemini_mock.await_count == 1


# TEST 5: Gemini has an invalid API key
@pytest.mark.asyncio
async def test_invalid_api_key(gemini_mock):

    gemini_mock.side_effect = errors.ClientError(
        401,
        {
            "error": {
                "code": 401,
                "message": "Invalid API key",
                "status": "UNAUTHENTICATED"
            }
        }
    )

    with patch.object(
        llm_service, "call_groq",
        new_callable=AsyncMock,
        return_value="Groq authentication recovery"
    ):

        result = await llm_service.generate_with_fallback(
            "Test question"
        )

    assert result == "Groq authentication recovery"

    # No unnecessary retries for invalid credentials
    assert gemini_mock.await_count == 1


# TEST 6: Both providers fail
@pytest.mark.asyncio
async def test_all_providers_fail(gemini_mock):

    gemini_mock.side_effect = server_unavailable()

    with patch.object(
        llm_service.asyncio, "sleep",
        new_callable=AsyncMock
    ), patch.object(
        llm_service, "call_groq",
        new_callable=AsyncMock,
        return_value=None
    ) as groq:

        result = await llm_service.generate_with_fallback(
            "Test question"
        )

    assert result is None
    assert gemini_mock.await_count == 2
    groq.assert_awaited_once()

@pytest.mark.asyncio
async def test_open_circuit_skips_gemini():

    circuit = llm_service.gemini_circuit

    circuit.record_failure(circuit.allow_request())
    circuit.record_failure(circuit.allow_request())

    with patch.object(
        llm_service,
        "call_gemini",
        new_callable=AsyncMock
    ) as gemini, patch.object(
        llm_service,
        "call_groq",
        new_callable=AsyncMock,
        return_value="Groq report"
    ) as groq:

        result = await llm_service.generate_with_fallback(
            "Test question"
        )

    assert result == "Groq report"

    gemini.assert_not_awaited()
    groq.assert_awaited_once()

#what we are testing 
'''
Test case	          Expected behavior
Gemini success	      No unnecessary Groq calls
Temporary 503	      Retry Gemini and recover
Continuous 503	      Automatically switch to Groq
Timeout	              Switch to Groq
Invalid credentials	  Skip unnecessary retries
Both providers fail	  Return None safely 

'''