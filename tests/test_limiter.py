from app.limiter import MemoryRateLimiter
import pytest
from fastapi import HTTPException

def test_expired_window():
    now = [0.0]
    limiter = MemoryRateLimiter(limit=1, window_seconds=60, clock=lambda: now[0])
    limiter.check("A")          
    now[0] = 60.0               
    limiter.check("A")          

def test_clients_independent():
    now = [0.0]
    limiter = MemoryRateLimiter(limit=1, window_seconds=60, clock=lambda: now[0])
    limiter.check("A")        
    limiter.check("B")      

def test_limit_reached():
    now = [0.0]
    limiter = MemoryRateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    limiter.check("A")
    limiter.check("A")
    with pytest.raises(HTTPException) as exc:
        limiter.check("A")
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "60"

def test_retry_after_positive():
    now = [10.0]
    limiter = MemoryRateLimiter(limit=1, window_seconds=60, clock=lambda: now[0])
    limiter.check("A")      
    now[0] = 15.0              
    with pytest.raises(HTTPException) as exc:
        limiter.check("A")
    wait = int(exc.value.headers["Retry-After"])
    assert wait >= 1
    assert wait == 55          