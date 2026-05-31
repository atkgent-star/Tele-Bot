# Hướng Dẫn Tích Hợp Telegram Bot Module (Integration Guide)

Tài liệu này hướng dẫn cách nhúng (tích hợp) **Telegram Bot Module** vào các dự án Host App (như AI Trading, VanLy) bằng FastAPI và Pydantic.

---

## 1. Các Biến Môi Trường Cần Thiết (Environment Variables)
Trước khi khởi chạy, Host App cần cấu hình các biến môi trường sau trong file `.env`:

| Biến Môi Trường | Kiểu dữ liệu | Bắt buộc | Mô tả |
|---|---|---|---|
| `TELEGRAM_BOT_TOKENS` | `str` | **Có** | Danh sách Token của các Bot, cách nhau bằng dấu phẩy. VD: `token1,token2` |
| `TELEGRAM_SECRET_KEY` | `str` | Không | Key mã hóa 32-byte url-safe base64 để bảo mật dữ liệu lưu cache. Nếu bỏ trống, chế độ mã hóa AES sẽ tắt (Dev Mode) |
| `TELEGRAM_RATE_LIMIT_SEC`| `int` | Không | Giới hạn giãn cách gửi tin nhắn của User (Mặc định: `2`) |
| `TELEGRAM_BROADCAST_LIMIT`| `int` | Không | Giới hạn số lượng tin nhắn Broadcast tối đa phát đi mỗi giây (Mặc định: `25`) |

---

## 2. Quy Trình Tích Hợp 4 Bước

### Bước 1: Copy Module `telegram_bot`
Copy toàn bộ thư mục `src/telegram_bot` vào bên trong thư mục `src/` của Host App.

### Bước 2: Cài Đặt Thư Viện
Host App cần cài đặt các thư viện sau:
```bash
pip install aiogram fastapi pydantic cryptography
```

### Bước 3: Implement Interface
Tạo một file triển khai logic (VD: `src/my_bot_handler.py`) kế thừa từ `HostAppInterface` để xử lý logic kinh doanh riêng của dự án. Xem chi tiết code mẫu ở phần 3.

### Bước 4: Khởi Tạo Trong FastAPI Startup
Nhúng module vào FastAPI App ở file chính (VD: `src/main.py`):
```python
from fastapi import FastAPI
from telegram_bot.setup import setup_telegram_module, start_telegram_workers
from telegram_bot.cache import InMemoryCacheBackend
from telegram_bot.router import router as telegram_router
from my_bot_handler import MyHostAppLogic
import asyncio

app = FastAPI()

# 1. Khởi tạo Logic và Cache
cache = InMemoryCacheBackend()
host_logic = MyHostAppLogic()

# 2. Khởi tạo Telegram Module
dp, registry, broadcast_service = setup_telegram_module(cache, host_logic)

# 3. Kích hoạt Webhook Router của Bot vào FastAPI
app.include_router(telegram_router)

# 4. Kích hoạt Broadcast Worker chạy ngầm trong Lifespan FastAPI
@app.on_event("startup")
async def startup_event():
    # Đăng ký các Bot Token vào Registry
    # (Thường lấy danh sách từ biến môi trường TELEGRAM_BOT_TOKENS)
    tokens = ["token_bot_1", "token_bot_2"]
    for token in tokens:
        await registry.register_bot(token)
        
    # Kích hoạt Worker ngầm để bốc tin gửi hàng loạt
    asyncio.create_task(start_telegram_workers(broadcast_service))
```

---

## 3. Quản Lý Phát Sóng Tin Nhắn (Broadcast)
Để gửi tin nhắn thông báo/cảnh báo hàng loạt tới nhiều User cùng một lúc từ phía Host App, hãy gọi REST API:

- **Endpoint**: `POST /api/v1/telegram/broadcast`
- **Headers**: `Content-Type: application/json`
- **Payload mẫu**:
```json
{
  "bot_token": "token_bot_1",
  "chat_id": 12345678,
  "message_type": "text",
  "text": "🚨 <b>CẢNH BÁO THỊ TRƯỜNG</b>\nChỉ số VN30 vừa giảm sâu quá ngưỡng hỗ trợ! Vui lòng kiểm tra lại danh mục."
}
```
API này sẽ trả về ngay lập tức `{ "status": "queued" }`. Gói tin được đưa vào hàng đợi thông minh để gửi từ từ, đảm bảo Bot không bị Telegram khóa vì spam.
