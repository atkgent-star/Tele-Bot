"""
Cache Backend - Abstraction layer cho phép chuyển đổi giữa Redis và InMemory.
"""
from abc import ABC, abstractmethod
from typing import Any, Optional, Dict
import time

class CacheBackend(ABC):
    """Interface định nghĩa các thao tác Cache bắt buộc."""
    
    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, expire_seconds: Optional[int] = None) -> None:
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        pass

    @abstractmethod
    async def push_queue(self, queue_name: str, value: Any) -> None:
        pass

    @abstractmethod
    async def pop_queue(self, queue_name: str, timeout: int = 0) -> Optional[Any]:
        pass
        
    @abstractmethod
    async def qsize(self, queue_name: str) -> int:
        pass
class InMemoryCacheBackend(CacheBackend):
    """
    Triển khai Cache trên RAM (Dictionary).
    Dành cho Giai đoạn 1 (Chạy Local) hoặc Fallback khi Redis chết.
    """
    
    def __init__(self):
        import asyncio
        # Lưu dữ liệu dạng: { "key": {"value": Any, "expire_at": float} }
        self._store: Dict[str, Dict[str, Any]] = {}
        self._queues: Dict[str, asyncio.Queue] = {}

    async def get(self, key: str) -> Optional[Any]:
        if key not in self._store:
            return None
            
        data = self._store[key]
        expire_at = data.get("expire_at")
        
        if expire_at is not None and time.time() > expire_at:
            # Key đã hết hạn -> Xóa và trả về None
            del self._store[key]
            return None
            
        return data.get("value")

    async def set(self, key: str, value: Any, expire_seconds: Optional[int] = None) -> None:
        expire_at = time.time() + expire_seconds if expire_seconds else None
        self._store[key] = {
            "value": value,
            "expire_at": expire_at
        }

    async def delete(self, key: str) -> None:
        if key in self._store:
            del self._store[key]

    async def push_queue(self, queue_name: str, value: Any) -> None:
        import asyncio
        if queue_name not in self._queues:
            self._queues[queue_name] = asyncio.Queue()
        await self._queues[queue_name].put(value)

    async def pop_queue(self, queue_name: str, timeout: int = 0) -> Optional[Any]:
        import asyncio
        if queue_name not in self._queues:
            self._queues[queue_name] = asyncio.Queue()
        
        try:
            if timeout > 0:
                item = await asyncio.wait_for(self._queues[queue_name].get(), timeout=timeout)
            else:
                item = await self._queues[queue_name].get()
            self._queues[queue_name].task_done()
            return item
        except asyncio.TimeoutError:
            return None

    async def qsize(self, queue_name: str) -> int:
        if queue_name not in self._queues:
            return 0
        return self._queues[queue_name].qsize()
