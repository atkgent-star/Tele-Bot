# API Specification: Reusable Telegram Bot Module

**Version**: 1.0  
**Base Path**: `/api/v1/telegram`  
**Authentication**: Internal API Key (Host App → Bot endpoints)

---

## 1. Webhook Endpoint (Telegram → Bot)

### POST /api/v1/telegram/{bot_token}/webhook

**Purpose**: Nhận Updates từ Telegram Cloud.  
**Auth**: Telegram Secret Token (header `X-Telegram-Bot-Api-Secret-Token`)

**Request Body** (Telegram Update JSON):
```json
{
  "update_id": 123456789,
  "message": {
    "message_id": 100,
    "from": {
      "id": 123456,
      "first_name": "Minh",
      "username": "minh_trader"
    },
    "chat": {
      "id": 123456,
      "type": "private"
    },
    "date": 1717142400,
    "text": "/report VN30F1M",
    "reply_to_message": null
  }
}
```

**Response** (luôn trả 200 ngay lập tức):
```json
{
  "ok": true
}
```

**Logic**: Nhận → trả 200 → đẩy vào `BackgroundTasks` → xử lý async.

---

## 2. Broadcast Endpoint (Host App → Bot)

### POST /api/v1/telegram/broadcast

**Purpose**: Host App trigger gửi tin nhắn hàng loạt.  
**Auth**: Internal API Key (`X-Bot-Api-Key` header)

**Request Body**:
```json
{
  "bot_token": "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
  "message": "🚨 THIÊN NGA ĐEN: VN30 giảm -7%! Đề xuất: Cắt lỗ ngay.",
  "parse_mode": "HTML",
  "target": ["-100123456", "-100789012"]
}
```

**Hoặc gửi cho danh sách cụ thể**:
```json
{
  "bot_token": "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
  "message": "📊 Báo cáo VIP hàng ngày đã sẵn sàng.",
  "parse_mode": "HTML",
  "target": ["123456", "789012", "345678"]
}
```

**Response 202 Accepted**:
```json
{
  "success": true,
  "data": {
    "job_id": "bc_uuid_123",
    "total_recipients": 10000,
    "status": "queued",
    "estimated_time_seconds": 400
  }
}
```

**Error Responses**:
```json
// 401 Unauthorized
{
  "success": false,
  "error": {
    "code": "INVALID_API_KEY",
    "message": "API Key không hợp lệ hoặc đã hết hạn"
  }
}

// 400 Bad Request
{
  "success": false,
  "error": {
    "code": "EMPTY_MESSAGE",
    "message": "Nội dung tin nhắn không được để trống"
  }
}
```

---

## 3. Health Check Endpoint

### GET /api/v1/telegram/health

**Purpose**: Kiểm tra sức khỏe module Bot.  
**Auth**: Không cần (public endpoint)

**Response 200 OK**:
```json
{
  "status": "healthy",
  "uptime_seconds": 86400,
  "components": {
    "redis": {
      "status": "connected",
      "latency_ms": 1.2
    },
    "telegram_api": {
      "status": "reachable",
      "circuit_breaker": "closed"
    },
    "broadcast_queue": {
      "status": "idle",
      "pending_messages": 0
    }
  },
  "mode": "webhook",
  "version": "1.0.0"
}
```

**Response 503 Service Unavailable** (Redis down):
```json
{
  "status": "degraded",
  "uptime_seconds": 86400,
  "components": {
    "redis": {
      "status": "disconnected",
      "error": "Connection refused"
    },
    "telegram_api": {
      "status": "reachable",
      "circuit_breaker": "closed"
    }
  },
  "mode": "webhook",
  "version": "1.0.0"
}
```

---

## 4. Broadcast Status Endpoint

### GET /api/v1/telegram/broadcast/{job_id}

**Purpose**: Kiểm tra tiến độ Broadcast.  
**Auth**: Internal API Key

**Response 200 OK**:
```json
{
  "success": true,
  "data": {
    "job_id": "bc_uuid_123",
    "status": "running",
    "total": 10000,
    "sent": 4500,
    "failed": 23,
    "progress_percent": 45.0,
    "started_at": "2026-05-31T01:50:00+07:00",
    "estimated_remaining_seconds": 220
  }
}
```

---

## 5. Balance Update Endpoint (Host App → Bot Cache)

### POST /api/v1/telegram/balance/update

**Purpose**: Host App thông báo cho Bot cập nhật balance cache khi user nạp/trừ tiền.  
**Auth**: Internal API Key

**Request Body**:
```json
{
  "app_user_id": "usr_abc123",
  "new_balance": 75000
}
```

**Response 200 OK**:
```json
{
  "success": true,
  "data": {
    "telegram_id": 123456,
    "balance_cache": 75000,
    "updated_at": "2026-05-31T01:50:00+07:00"
  }
}
```

**Response 404 Not Found** (user chưa link Telegram):
```json
{
  "success": false,
  "error": {
    "code": "USER_NOT_LINKED",
    "message": "Người dùng này chưa liên kết tài khoản Telegram"
  }
}
```

---

## 6. Host App Interface Contract (Python ABC)

Đây là interface mà Host App phải implement để cắm vào Bot:

```python
from abc import ABC, abstractmethod
from typing import AsyncGenerator, Optional
from telegram_bot.schemas import UnifiedDTO, LinkResult, MediaResult

class HostAppInterface(ABC):
    """
    Interface giao tiếp giữa Bot Module và Host App.
    Host App implement class này và truyền vào TelegramBot constructor.
    """

    @abstractmethod
    async def on_message(self, dto: UnifiedDTO) -> AsyncGenerator[str, None]:
        """
        Xử lý tin nhắn text từ user.
        Trả về AsyncGenerator để Bot stream từng phần.

        Args:
            dto: UnifiedDTO chứa thông tin tin nhắn đã chuẩn hoá

        Yields:
            str: Từng phần text response (sẽ được stream qua Telegram)
        """
        ...

    @abstractmethod
    async def on_account_link(
        self, telegram_id: int, deep_link_payload: str
    ) -> LinkResult:
        """
        Xử lý Deep Linking khi user ấn /start {UUID}.

        Args:
            telegram_id: Telegram user ID
            deep_link_payload: UUID payload từ web app

        Returns:
            LinkResult: Kết quả link (success, user_name, balance)
        """
        ...

    async def on_media(
        self, telegram_id: int, file_bytes: bytes, mime_type: str,
        caption: Optional[str] = None
    ) -> str:
        """
        Optional: Xử lý file media (ảnh/audio) từ user.
        Default: trả thông báo chưa hỗ trợ.

        Args:
            telegram_id: Telegram user ID
            file_bytes: Nội dung file dạng bytes
            mime_type: MIME type (image/jpeg, audio/ogg, ...)
            caption: Caption đi kèm file (nếu có)

        Returns:
            str: Response text gửi lại cho user
        """
        return "Chức năng xử lý file chưa được hỗ trợ."

    async def on_balance_check(self, app_user_id: str) -> int:
        """
        Optional: Kiểm tra số dư thực tế từ Host App DB.
        Default: trả 0.

        Args:
            app_user_id: ID user trong Host App

        Returns:
            int: Số dư hiện tại (VND)
        """
        return 0
```

---

## 7. Pydantic DTO Schemas

```python
from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum

class MessageType(str, Enum):
    TEXT = "text"
    COMMAND = "command"
    CALLBACK = "callback"
    MEDIA = "media"

class UnifiedDTO(BaseModel):
    """DTO chuẩn hoá từ Telegram Update, che giấu complexity của Telegram API."""
    bot_token: str                         # Để Host App biết Update đến từ Bot nào
    telegram_id: int
    chat_id: int
    message_id: int
    message_type: MessageType
    text: Optional[str] = None
    command: Optional[str] = None          # "report" (không có /)
    args: List[str] = Field(default_factory=list)  # ["VN30F1M"]
    callback_data: Optional[str] = None
    callback_uuid: Optional[str] = None    # UUID cho idempotency
    reply_to_message_id: Optional[int] = None
    thread_context: Optional[dict] = None  # Loaded từ Redis
    app_user_id: Optional[str] = None      # Từ session lookup
    username: Optional[str] = None
    first_name: Optional[str] = None

class LinkResult(BaseModel):
    success: bool
    user_name: Optional[str] = None
    balance: int = 0
    error_message: Optional[str] = None

class BroadcastPayload(BaseModel):
    bot_token: str = Field(..., description="Token của Bot sẽ gửi tin nhắn")
    message: str = Field(..., min_length=1, max_length=4096)
    parse_mode: str = "HTML"
    target: str | List[str] = "all"  # "all" hoặc list telegram_ids/group_ids
```

---

## API Design Principles

1. **Webhook luôn trả 200 ngay**: Không để Telegram retry (gây duplicate processing).
2. **Broadcast trả 202 Accepted**: Async processing, client poll status riêng.
3. **Internal endpoints dùng API Key**: Không expose ra public internet.
4. **Error format nhất quán**: `{ success, error: { code, message } }`.
5. **Versioning**: `/v1/` trong path cho forward compatibility.
