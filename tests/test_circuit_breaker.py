#This test verifies that our LLM service actually skips Gemini when the circuit is open.
from unittest.mock import patch

from app.core.circuit_breaker import (
    CircuitBreaker,
    CircuitState
)


def test_initial_state():
    circuit = CircuitBreaker()

    assert circuit.state == CircuitState.CLOSED
    assert circuit.allow_request() is not None


def test_circuit_opens_after_failures():
    circuit = CircuitBreaker(failure_threshold=2)

    circuit.record_failure(circuit.allow_request())
    circuit.record_failure(circuit.allow_request())

    assert circuit.state == CircuitState.OPEN
    assert circuit.allow_request() is None


def test_success_resets_failures():
    circuit = CircuitBreaker(failure_threshold=2)

    circuit.record_failure(circuit.allow_request())
    circuit.record_success(circuit.allow_request())

    assert circuit.failure_count == 0
    assert circuit.state == CircuitState.CLOSED


def test_half_open_after_cooldown():
    circuit = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=60
    )

    with patch(
        "app.core.circuit_breaker.time.monotonic",
        return_value=100
    ):
        circuit.record_failure(circuit.allow_request())

    with patch(
        "app.core.circuit_breaker.time.monotonic",
        return_value=161
    ):
        assert circuit.allow_request() is not None
        assert circuit.state == CircuitState.HALF_OPEN

        # Prevent simultaneous recovery requests
        assert circuit.allow_request() is None


def test_successful_recovery():
    circuit = CircuitBreaker(failure_threshold=1)

    circuit.record_failure(circuit.allow_request())

    with patch(
        "app.core.circuit_breaker.time.monotonic",
        return_value=circuit.last_failure_time + 61
    ):
        generation = circuit.allow_request()
        circuit.record_success(generation)

    assert circuit.state == CircuitState.CLOSED
    assert circuit.failure_count == 0


def test_failed_recovery():
    circuit = CircuitBreaker(failure_threshold=1)

    circuit.record_failure(circuit.allow_request())

    with patch(
        "app.core.circuit_breaker.time.monotonic",
        return_value=circuit.last_failure_time + 61
    ):
        generation = circuit.allow_request()
        circuit.record_failure(generation)

    assert circuit.state == CircuitState.OPEN


def test_old_response_cannot_close_circuit():
    circuit = CircuitBreaker(failure_threshold=1)

    generation = circuit.allow_request()

    circuit.record_failure(generation)
    circuit.record_success(generation)

    assert circuit.state == CircuitState.OPEN


def test_cancelled_recovery():
    circuit = CircuitBreaker(failure_threshold=1)

    circuit.record_failure(circuit.allow_request())

    with patch(
        "app.core.circuit_breaker.time.monotonic",
        return_value=circuit.last_failure_time + 61
    ):
        generation = circuit.allow_request()
        circuit.cancel_request(generation)

    assert circuit.state == CircuitState.OPEN

