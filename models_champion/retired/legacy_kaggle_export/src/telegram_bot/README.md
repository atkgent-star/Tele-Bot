# Telegram Bot Module (Embeddable Core Foundation)

**Phiên bản:** `v1.1.0`  
**Kiến trúc:** Modular Monolith & Zero-Trust Security  
**Mục đích:** Cung cấp giải pháp đóng gói hoàn chỉnh để nhúng một Telegram Bot vào bất kỳ ứng dụng backend nào (AI Trading, Vanly, v.v.) thông qua FastAPI.

---

## 🌟 Tính Năng Nổi Bật

1. **Plug-and-Play**: Triển khai logic bằng cách kế thừa `HostAppInterface`, không cần đụng vào Core Code của Bot.
2. **Zero-Trust Security**: Đảm bảo Token không bao giờ lộ dưới Frontend (Cung cấp sẵn `security-sdk.js` 3 lớp phòng vệ).
3. **Async Streaming**: Hỗ trợ xuất text theo dạng "đang gõ" (typing) dành cho AI (LLM integration) mượt mà.
4. **Smart Broadcast**: Bắn hàng ngàn tin nhắn mà không sợ bị Telegram khóa (429 Rate Limit) nhờ Queue và Exponential Backoff Worker.
5. **Fail-fast Config**: Tự kiểm tra biến môi trường lúc khởi chạy.

---

## 🚀 Quick Start (Tích Hợp Trong 5 Phút)

### 1. Copy thư mục
Copy toàn bộ thư mục `src/telegram_bot` vào dự án của bạn (ví dụ: `src/telegram_bot`).

### 2. Định nghĩa biến môi trường
Mở file `.env` của dự án bạn, thêm:
```env
TELEGRAM_BOT_TOKENS="123456789:YOUR_BOT_TOKEN_HERE"
```

### 3. Implement Interface
Tạo file `my_logic.py` ở dự án của bạn:
```python
from telegram_bot import HostAppInterface, UnifiedDTO
from typing import AsyncGenerator

class MyBotLogic(HostAppInterface):
    async def on_message(self, data: UnifiedDTO) -> AsyncGenerator[str, None]:
        yield f"Bạn vừa nói: {data.text}"
```

### 4. Khởi chạy cùng FastAPI (Polling Mode)
Mở file `main.py`:
```python
from fastapi import FastAPI
from telegram_bot import setup_telegram_module, start_telegram_workers, InMemoryCacheBackend
from my_logic import MyBotLogic
from aiogram import Bot
import asyncio

app = FastAPI()
dp, registry, broadcast = setup_telegram_module(InMemoryCacheBackend(), MyBotLogic())

@app.on_event("startup")
async def startup_event():
    # Chạy Polling (Dev mode)
    bot = Bot(token="123456789:YOUR_BOT_TOKEN_HERE")
    asyncio.create_task(dp.start_polling(bot))
    # Chạy Broadcast Queue
    asyncio.create_task(start_telegram_workers(broadcast))
```

---

## 📖 Tài Liệu Tham Khảo (Docs)
Module này đi kèm một bộ tài liệu cực kỳ đồ sộ nằm trong thư mục `docs/`.
1. **[Integration Guide](../../docs/integration/integration-guide.md)**: Hướng dẫn nhúng Webhook/Polling chi tiết.
2. **[Customization Guide](../../docs/integration/customization-guide.md)**: Hướng dẫn override Cache/Middleware.
3. **[Troubleshooting](../../docs/integration/troubleshooting.md)**: Cẩm nang gỡ lỗi khi có sự cố.
4. **[Frontend Security Guide](../../docs/integration/frontend-security-guide.md)**: Cách dùng `security-sdk.js`.
