import pytest

from app.limiter import limiter


@pytest.fixture(autouse=True)
def isolate_rate_limits_between_tests():
    # Existing API tests share the TestClient source IP. Keep the limiter off
    # unless a test explicitly exercises a rate-limited endpoint.
    limiter.enabled = False
    limiter.reset()
    yield
    limiter.enabled = False
    limiter.reset()
