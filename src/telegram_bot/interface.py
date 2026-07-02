"""
Interface - Hợp đồng giao tiếp giữa Bot Module và Host App.
"""
from abc import ABC, abstractmethod
from typing import AsyncGenerator, Optional
from .schemas import UnifiedDTO, LinkResult

class HostAppInterface(ABC):
    """
    Interface bắt buộc Host App phải implement để nhúng Bot Module.
    """

    @abstractmethod
    async def on_message(self, dto: UnifiedDTO) -> AsyncGenerator[str, None]:
        """
        Xử lý tin nhắn text từ user.
        Trả về AsyncGenerator để Bot stream từng phần.
        """
        ...

    @abstractmethod
    async def on_account_link(self, telegram_id: int, deep_link_payload: str) -> LinkResult:
        """
        Xử lý Deep Linking khi user ấn /start {UUID}.
        """
        ...

    @abstractmethod
    async def on_callback(self, dto: UnifiedDTO) -> Optional[str]:
        """
        Xử lý sự kiện khi user nhấn vào nút Inline Keyboard.
        Trả về chuỗi thông báo pop-up trên Telegram nếu cần.
        """
        ...

    async def on_media(
        self, telegram_id: int, file_bytes: bytes, mime_type: str,
        caption: Optional[str] = None
    ) -> str:
        """
        Xử lý file media. Mặc định trả về thông báo chưa hỗ trợ.
        """
        return "Chức năng xử lý file chưa được hỗ trợ."
