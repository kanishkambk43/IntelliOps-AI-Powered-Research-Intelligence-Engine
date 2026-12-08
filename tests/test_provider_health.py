from app.core.provider_health import ProviderHealthTracker

def test_initial_metrics():

    tracker = ProviderHealthTracker()

    metrics = tracker.get_metrics("gemini")

    assert metrics["total_requests"] == 0
    assert metrics["success_rate"] is None
    assert metrics["last_outcome"] == "unknown"

def test_successful_request():

    tracker = ProviderHealthTracker()

    tracker.record_success("gemini", 2.0)

    metrics = tracker.get_metrics("gemini")

    assert metrics["total_requests"] == 1
    assert metrics["successful_requests"] == 1
    assert metrics["success_rate"] == 100.0
    assert metrics["last_success"] is not None

def test_failed_request():

    tracker = ProviderHealthTracker()

    tracker.record_failure("gemini", 3.0)

    metrics = tracker.get_metrics("gemini")

    assert metrics["failed_requests"] == 1
    assert metrics["success_rate"] == 0.0
    assert metrics["last_failure"] is not None

def test_success_rate():

    tracker = ProviderHealthTracker()

    tracker.record_success("gemini", 2.0)
    tracker.record_success("gemini", 2.0)
    tracker.record_failure("gemini", 2.0)

    metrics = tracker.get_metrics("gemini")

    assert metrics["success_rate"] == 66.67

def test_average_latency():

    tracker = ProviderHealthTracker()

    tracker.record_success("gemini", 2.0)
    tracker.record_failure("gemini", 4.0)

    metrics = tracker.get_metrics("gemini")

    assert metrics["average_latency_seconds"] == 3.0

def test_independent_providers():

    tracker = ProviderHealthTracker()

    tracker.record_failure("gemini", 2.0)
    tracker.record_success("groq", 1.0)

    gemini = tracker.get_metrics("gemini")
    groq = tracker.get_metrics("groq")

    assert gemini["failed_requests"] == 1
    assert groq["successful_requests"] == 1
    assert groq["failed_requests"] == 0

def test_cancelled_request():

    tracker = ProviderHealthTracker()

    tracker.record_success("gemini", 2.0)
    tracker.record_cancellation("gemini")

    metrics = tracker.get_metrics("gemini")

    assert metrics["total_requests"] == 2
    assert metrics["cancelled_requests"] == 1
    assert metrics["failed_requests"] == 0
    assert metrics["success_rate"] == 100.0
    assert metrics["average_latency_seconds"] == 2.0