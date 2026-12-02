
import time

from enum import Enum


class CircuitState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:

    def __init__(
        self,
        failure_threshold: int = 2,
        recovery_timeout: float = 60.0
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0.0

        self._generation = 0

    def allow_request(self) -> int | None:

        if self.state == CircuitState.CLOSED:
            return self._generation

        if self.state == CircuitState.OPEN:

            elapsed = time.monotonic() - self.last_failure_time

            if elapsed >= self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self._generation += 1
                return self._generation

        return None

    def record_success(self, generation: int):

        if generation != self._generation:
            return

        if self.state == CircuitState.HALF_OPEN:
            self._generation += 1

        self.failure_count = 0
        self.state = CircuitState.CLOSED

    def record_failure(self, generation: int):

        if generation != self._generation:
            return

        self.failure_count += 1
        self.last_failure_time = time.monotonic()

        if (
            self.state == CircuitState.HALF_OPEN
            or self.failure_count >= self.failure_threshold
        ):
            self.state = CircuitState.OPEN
            self._generation += 1

    def cancel_request(self, generation: int):

        if (
            generation == self._generation
            and self.state == CircuitState.HALF_OPEN
        ):
            self.state = CircuitState.OPEN
            self.last_failure_time = time.monotonic()
            self._generation += 1
