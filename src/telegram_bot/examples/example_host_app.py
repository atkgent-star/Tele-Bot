"""
File code mẫu hướng dẫn Host App triển khai HostAppInterface.
Copy file này hoặc kế thừa lớp này để bắt đầu xử lý logic kinh doanh.
"""
from typing import AsyncGenerator
import asyncio

from telegram_bot.interface import HostAppInterface
from telegram_bot.schemas import UnifiedDTO, LinkResult

class MyHostAppLogic(HostAppInterface):
    async def on_message(self, dto: UnifiedDTO) -> AsyncGenerator[str, None]:
        """
        Nơi tiếp nhận tin nhắn từ User gửi tới Bot, xử lý bằng LLM/AI
        và trả về luồng chữ (Generator - Typing Effect).
        """
        user_name = dto.first_name or "Bạn"
        user_msg = dto.text
        
        yield f"Xin chào <b>{user_name}</b>! Tôi đã nhận được yêu cầu.\n"
        await asyncio.sleep(1) # Giả lập AI xử lý
        
        yield f"Bạn vừa nói: <i>\"{user_msg}\"</i> đúng không?\n"
        await asyncio.sleep(1)
        
        yield "Đây là câu trả lời mượt mà tự động từ AI Trading! 🚀"

    async def on_account_link(self, telegram_id: int, uuid_payload: str) -> LinkResult:
        """
        Xử lý khi User bấm vào Link kết nối tài khoản từ Frontend Web App.
        Ví dụ: t.me/Bot?start=UUID
        """
        # Giả lập truy vấn Database của Host App bằng UUID để tìm User tương ứng
        if uuid_payload.startswith("valid_uuid_"):
            return LinkResult(
                success=True,
                user_name="John Doe",
                balance=25000000 # 25 triệu VNĐ
            )
        
        # Thất bại
        return LinkResult(
            success=False,
            error_message="Mã liên kết (UUID) đã hết hạn hoặc không tồn tại."
        )
