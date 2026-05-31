import pytest
import os
import sys
from typing import AsyncGenerator

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../src')))

from telegram_bot import setup_telegram_module, HostAppInterface, UnifiedDTO, InMemoryCacheBackend

class MockHostApp(HostAppInterface):
    """Mock implementation của Host App Interface để test."""
    async def on_message(self, data: UnifiedDTO) -> AsyncGenerator[str, None]:
        yield f"Mock Reply to: {data.text}"
        
    async def on_account_link(self, data: UnifiedDTO, uuid: str) -> bool:
        return True

def test_setup_telegram_module_smoke():
    """
    Smoke Test: Kiểm tra hàm khởi tạo cốt lõi của Module.
    Đảm bảo việc tiêm dependencies (Cache, Logic) và khởi tạo Dispatcher thành công.
    """
    # 1. Khởi tạo mock dependencies
    cache = InMemoryCacheBackend()
    host_logic = MockHostApp()
    
    # 2. Gọi hàm khởi tạo
    try:
        dp, registry, broadcast_service = setup_telegram_module(cache, host_logic)
        
        # 3. Assertions
        assert dp is not None, "Dispatcher không được khởi tạo."
        assert registry is not None, "BotRegistry không được khởi tạo."
        assert broadcast_service is not None, "BroadcastService không được khởi tạo."
        
        # Kiểm tra Router đã được gắn vào Dispatcher chưa
        assert len(dp.sub_routers) > 0, "Chưa có router nào được gắn vào Dispatcher."
        
    except Exception as e:
        pytest.fail(f"Khởi tạo module thất bại: {str(e)}")
