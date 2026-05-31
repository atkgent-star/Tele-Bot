import pytest
import asyncio
from telegram_bot.cache import InMemoryCacheBackend

@pytest.mark.asyncio
async def test_in_memory_cache_set_get():
    """Kiểm tra chức năng Set và Get cơ bản"""
    cache = InMemoryCacheBackend()
    
    await cache.set("user_123", "data_123")
    val = await cache.get("user_123")
    
    assert val == "data_123"
    
@pytest.mark.asyncio
async def test_in_memory_cache_expire():
    """Kiểm tra chức năng hết hạn (TTL)"""
    cache = InMemoryCacheBackend()
    
    # Set với expire 1 giây
    await cache.set("temp_key", "temp_val", expire_seconds=1)
    
    # Lấy ngay lập tức -> Phải còn
    assert await cache.get("temp_key") == "temp_val"
    
    # Đợi 1.5 giây -> Phải mất
    await asyncio.sleep(1.5)
    assert await cache.get("temp_key") is None

@pytest.mark.asyncio
async def test_in_memory_cache_delete():
    """Kiểm tra chức năng xóa"""
    cache = InMemoryCacheBackend()
    
    await cache.set("key", "val")
    await cache.delete("key")
    
    assert await cache.get("key") is None
