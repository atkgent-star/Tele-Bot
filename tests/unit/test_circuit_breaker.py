import pytest
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../src')))

from telegram_bot.services.circuit_breaker import CircuitBreaker

@pytest.mark.asyncio
async def test_circuit_breaker_success():
    """Circuit Breaker phải trả về kết quả bình thường khi không có lỗi."""
    cb = CircuitBreaker(max_failures=2, reset_timeout=1, call_timeout=1.0)
    
    async def success_func():
        return "OK"
        
    res = await cb.call(success_func)
    assert res == "OK"
    assert cb.state == "CLOSED"

@pytest.mark.asyncio
async def test_circuit_breaker_timeout():
    """Circuit Breaker phải ném TimeoutError và ghi nhận lỗi nếu hàm chạy quá chậm."""
    cb = CircuitBreaker(max_failures=2, reset_timeout=1, call_timeout=0.1)
    
    async def slow_func():
        await asyncio.sleep(0.5)
        return "OK"
        
    with pytest.raises(asyncio.TimeoutError):
        await cb.call(slow_func)
        
    assert cb.failures == 1

@pytest.mark.asyncio
async def test_circuit_breaker_open_state():
    """Circuit Breaker phải MỞ khi vượt quá max_failures và CHẶN các request tiếp theo."""
    cb = CircuitBreaker(max_failures=2, reset_timeout=1, call_timeout=1.0)
    
    async def fail_func():
        raise ValueError("Failed")
        
    # Lần 1: Lỗi, failures = 1
    with pytest.raises(ValueError):
        await cb.call(fail_func)
        
    # Lần 2: Lỗi, failures = 2 -> Vượt max_failures -> OPEN
    with pytest.raises(ValueError):
        await cb.call(fail_func)
        
    assert cb.state == "OPEN"
    
    # Lần 3: Phải bị chặn ngay ở cửa, ném ra Exception "Circuit is OPEN"
    with pytest.raises(Exception, match="Circuit is OPEN"):
        await cb.call(fail_func)
