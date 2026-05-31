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

### Bước 4: Khởi Tạo Bot trong FastAPI (2 Chế Độ)

Bạn có thể chạy Module theo một trong hai mô hình: **Webhook** (Dành cho Production) hoặc **Polling** (Dành cho Dev Local/Dự án đơn giản).

#### Cách A: Chế độ Webhook (Cho Production)
Nhúng router của Module vào FastAPI App (VD: `src/main.py`):
```python
from fastapi import FastAPI
from telegram_bot.setup import setup_telegram_module, start_telegram_workers
from telegram_bot.router import router as telegram_router
import asyncio

app = FastAPI()
dp, registry, broadcast_service = setup_telegram_module(cache, host_logic)

# Kích hoạt Webhook Router của Bot vào FastAPI
app.include_router(telegram_router)

@app.on_event("startup")
async def startup_event():
    # Đăng ký Bot Token
    await registry.register_bot("token_bot_1")
    # Khởi chạy Worker ngầm
    asyncio.create_task(start_telegram_workers(broadcast_service))
```

#### Cách B: Chế độ Long-Polling (Cho Local/Dev)
Polling không cần cấu hình Router hay Mạng mở port. Tiến trình sẽ chủ động kéo tin nhắn về:
```python
from fastapi import FastAPI
from telegram_bot.setup import setup_telegram_module, start_telegram_workers
from aiogram import Bot
import asyncio

app = FastAPI()
dp, registry, broadcast_service = setup_telegram_module(cache, host_logic)

@app.on_event("startup")
async def startup_event():
    # 1. Khởi tạo Bot Instance
    bot = Bot(token="token_bot_1")
    
    # 2. Khởi chạy Polling dưới dạng Task ngầm
    asyncio.create_task(dp.start_polling(bot))
    
    # 3. Khởi chạy Broadcast Worker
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
