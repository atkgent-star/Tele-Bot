import asyncio
from typing import AsyncGenerator
from src.telegram_bot.interface import HostAppInterface
from src.telegram_bot.schemas import UnifiedDTO, LinkResult

class DinhSoBotLogic(HostAppInterface):
    """
    Xử lý logic Telegram Bot riêng cho dự án Định Số.
    """
    async def on_message(self, dto: UnifiedDTO) -> AsyncGenerator[str, None]:
        user_name = dto.first_name or "bạn"
        user_msg = (dto.text or "").strip()
        
        # Kiểm tra nếu là câu hỏi hoặc lệnh tính PnL
        lower_msg = user_msg.lower()
        if any(lower_msg.startswith(p) for p in ("/ds-pnl", "/ds_pnl", "/dspnl", "/pnl", "ds-pnl", "ds_pnl", "dspnl", "pnl")):
            from src.services.pnl_calculator_service import PnLCalculatorService
            report = PnLCalculatorService.process_pnl_command(user_msg)
            yield report
            return

        # Generator giúp tạo hiệu ứng "typing..." trên Telegram
        yield f"Chào <b>{user_name}</b>, Định Số đã nhận được tin nhắn!\n"
        await asyncio.sleep(0.5)
        
        yield f"Nội dung bạn vừa gửi: <i>{user_msg}</i>\n"
        await asyncio.sleep(0.5)
        
        yield "Hệ thống Định Lượng AI (DestinyQuant) đang sẵn sàng phân tích... 🚀\n💡 Gõ <code>/ds-pnl</code> để tính toán PnL danh mục tức thì."

    async def on_account_link(self, telegram_id: int, uuid_payload: str) -> LinkResult:
        """
        Xử lý khi người dùng ấn vào Deep Link từ Website Định Số.
        """
        if uuid_payload.startswith("dinhso_"):
            return LinkResult(
                success=True,
                user_name="Hội Viên VIP Định Số",
                balance=0
            )
        return LinkResult(
            success=False,
            error_message="Mã liên kết không hợp lệ hoặc đã hết hạn."
        )
