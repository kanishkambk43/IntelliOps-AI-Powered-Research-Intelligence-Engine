from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import Lock

@dataclass
class ProviderMetrics:

    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    cancelled_requests: int = 0

    total_latency_seconds: float = 0.0

    last_success: str | None = None
    last_failure: str | None = None
    last_outcome: str = "unknown"

class ProviderHealthTracker:

    def __init__(self):

        self._metrics = {
            "gemini": ProviderMetrics(),
            "groq": ProviderMetrics(),
        }

        self._lock = Lock() #Protects shared metrics from concurrent modifications

    def record_success(
        self,
        provider: str,
        latency: float
    ):

        with self._lock:

            metrics = self._metrics[provider]

            metrics.total_requests += 1
            metrics.successful_requests += 1
            metrics.total_latency_seconds += latency

            metrics.last_success = datetime.now(
                timezone.utc
            ).isoformat()

            metrics.last_outcome = "success"

    def record_failure(
        self,
        provider: str,
        latency: float
    ):

        with self._lock:

            metrics = self._metrics[provider]

            metrics.total_requests += 1
            metrics.failed_requests += 1
            metrics.total_latency_seconds += latency

            metrics.last_failure = datetime.now(
                timezone.utc
            ).isoformat()

            metrics.last_outcome = "failure"

    def record_cancellation(self, provider: str):

        with self._lock:

            metrics = self._metrics[provider]

            metrics.total_requests += 1
            metrics.cancelled_requests += 1

    def get_metrics(self, provider: str) -> dict:

        with self._lock:

            metrics = self._metrics[provider]

            completed_requests = (
                metrics.successful_requests
                + metrics.failed_requests
            )

            success_rate = (
                metrics.successful_requests
                / completed_requests * 100
                if completed_requests else None
            )

            average_latency = (
                metrics.total_latency_seconds
                / completed_requests
                if completed_requests else None
            )

            result = asdict(metrics)

            result["success_rate"] = (
                round(success_rate, 2)
                if success_rate is not None else None
            )

            result["average_latency_seconds"] = (
                round(average_latency, 3)
                if average_latency is not None else None
            )

            return result

    def get_all_metrics(self) -> dict:

        return {
            provider: self.get_metrics(provider)
            for provider in self._metrics
        }

provider_health = ProviderHealthTracker()