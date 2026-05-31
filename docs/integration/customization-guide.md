# Hướng Dẫn Tùy Chỉnh (Customization Guide)

Tài liệu này hướng dẫn các Developer cách "ghi đè" (override) logic hoặc mở rộng tính năng của Telegram Bot Module sao cho phù hợp với đặc thù nghiệp vụ của từng dự án (AI Trading, VanLy, Định Số...) mà **không làm thay đổi mã nguồn cốt lõi (core code)** của Module.

---

## 1. Triển khai Logic thông qua `HostAppInterface`

Cách tốt nhất để tùy chỉnh Bot là triển khai chi tiết các hàm trong `HostAppInterface`. Bạn bắt buộc phải tạo một class kế thừa từ interface này.

### Ví dụ: Xử lý Lệnh (Commands) và Text
Mặc định, mọi tin nhắn văn bản sẽ được truyền vào hàm `on_message`. Bạn có thể phân loại lệnh ngay trong hàm này:

```python
from telegram_bot.interface import HostAppInterface
from telegram_bot.schemas import UnifiedDTO
from typing import AsyncGenerator

class AI_Trading_BotLogic(HostAppInterface):
    async def on_message(self, data: UnifiedDTO) -> AsyncGenerator[str, None]:
        text = data.text.strip().lower()
        
        if text.startswith("/gia"):
            # Lấy mã cổ phiếu
            symbol = text.split(" ")[1].upper()
            yield f"Đang tra cứu giá cho mã {symbol}..."
            # ... Gọi API của AI Trading ...
            yield f"Giá hiện tại của {symbol} là 100.5 (Tăng 2%)"
        
        elif text == "/start":
            yield "Chào mừng bạn đến với AI Trading Bot! Gõ /help để xem danh sách lệnh."
        
        else:
            # Truyền đoạn chat cho LLM xử lý
            yield "Đang phân tích câu hỏi của bạn bằng AI..."
            # yield_from_llm()
            yield "Kết quả từ AI: ..."
```

## 2. Override Cơ Chế Lưu Trữ (Cache Backend)

Mặc định module sử dụng `InMemoryCacheBackend`. Khi scale dự án lên nhiều servers, bạn sẽ cần tùy chỉnh lại Cache để dùng Redis.
Thay vì sửa code trong Module, bạn chỉ cần tạo class implement `CacheBackend` bên ngoài thư mục Host App và inject vào:

```python
import redis.asyncio as redis
from telegram_bot.cache import CacheBackend

class MyRedisCache(CacheBackend):
    def __init__(self, redis_url="redis://localhost:6379"):
        self.r = redis.from_url(redis_url)

    async def get(self, key: str) -> str:
        val = await self.r.get(key)
        return val.decode("utf-8") if val else None

    async def set(self, key: str, value: str, ttl: int = 3600):
        await self.r.setex(key, ttl, value)
```

Lúc khởi tạo, thay vì gọi `InMemoryCacheBackend`, hãy truyền class này vào:
```python
cache = MyRedisCache()
dp, registry, broadcast = setup_telegram_module(cache, host_logic)
```

## 3. Tùy Chỉnh Bộ Lọc Ký Tự (Sanitizer)

Mặc định `SanitizerMiddleware` loại bỏ các thẻ HTML để chống XSS và Prompt Injection. Nếu dự án của bạn (ví dụ Định Số) yêu cầu người dùng gửi được Markdown hoặc công thức toán học đặc biệt, bạn có thể override Middleware:

1. Copy `SanitizerMiddleware` ra thư mục của dự án bạn.
2. Sửa lại logic RegEx lọc ký tự.
3. Thay thế middleware lúc `setup_telegram_module()`.

## 4. Middleware Động (Dynamic Middleware)

Nếu bạn muốn thêm các nghiệp vụ như Ghi Log toàn bộ lịch sử trò chuyện vào Database (để đối soát), hãy viết thêm Middleware chuẩn của `aiogram` và đăng ký nó trước khi Polling/Webhook chạy.

```python
from aiogram import BaseMiddleware

class DatabaseLoggingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        # Log trước khi xử lý
        print(f"Nhận tin nhắn mới: {event.message.text}")
        
        result = await handler(event, data)
        
        # Log sau khi xử lý
        print("Đã xử lý xong")
        return result

# Đăng ký vào Dispatcher sau khi chạy setup_telegram_module
dp.message.middleware(DatabaseLoggingMiddleware())
```
