from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi import HTTPException
from app.limiter import MemoryRateLimiter

def test_window_expiry_and_retry_after():
    now = [0.0]
    limiter = MemoryRateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    limiter.check("A")
    now[0] = 10
    limiter.check("A")
    now[0] = 15
    with pytest.raises(HTTPException) as err:
        limiter.check("A")
    assert err.value.status_code == 429 and err.value.headers["Retry-After"] == "45"
    assert len(limiter.history["A"]) == 2
    now[0] = 60
    limiter.check("A")
    assert list(limiter.history["A"]) == [10, 60]

def test_independent_clients():
    limiter = MemoryRateLimiter(limit=1, clock=lambda: 0)
    limiter.check("A")
    limiter.check("B")
    with pytest.raises(HTTPException):
        limiter.check("A")

def test_thread_safety():
    limiter = MemoryRateLimiter(limit=3, clock=lambda: 0)
    def check(_):
        try:
            limiter.check("A")
            return True
        except HTTPException:
            return False
    with ThreadPoolExecutor(max_workers=12) as pool:
        assert sum(pool.map(check, range(30))) == 3

@pytest.mark.parametrize("kwargs", [{"limit": 0}, {"window_seconds": 0}])
def test_bad_config(kwargs):
    with pytest.raises(ValueError):
        MemoryRateLimiter(**kwargs)
