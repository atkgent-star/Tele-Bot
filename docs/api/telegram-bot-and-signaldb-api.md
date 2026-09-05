---
title: API Reference - Telegram Bot Subsystem & SignalDB
description: Tài liệu tham chiếu API chi tiết cho phân hệ Telegram Bot (FastAPI Webhook, Handlers, DTO) và Cơ sở dữ liệu SignalDB (SQLite WAL, DailyDraw, Prediction)
keywords: [api, telegram-bot, signaldb, sqlite-wal, dailydraw, prediction, unified-dto]
robots: index, follow
---

# 🤖 API Reference: Telegram Bot Subsystem & SignalDB
### (Phân Hệ Giao Tiếp Telegram Bot & Cơ Sở Dữ Liệu Tín Hiệu Định Số)

> **Metadata**:
> - **Source Paths**: [`src/telegram_bot/`](file:///e:/GrowMindset/Dinh%20so/src/telegram_bot/), [`src/data/database.py`](file:///e:/GrowMindset/Dinh%20so/src/data/database.py)
> - **Kiến Trúc**: Asynchronous FastAPI Webhook Router + SQLAlchemy ORM (SQLite WAL Mode)
> - **Ngày Ban Hành**: 2026-09-04
> - **Chuẩn Tuân Thủ**: ABI v2.1+

---

## ⚡ 1. Tóm Tắt Nhanh (Quick Reference)

::: tip 💡 VAI TRÒ HỆ THỐNG
Phân hệ này đảm nhiệm hai nhiệm vụ sống còn trong hệ thống Định Số:
1. **Telegram Bot Subsystem**: Giao diện tương tác người dùng, phát sóng tín hiệu phân bổ vốn (Broadcast Signal), xác thực tài khoản qua Deep Link và chuyển đổi thông điệp thành `UnifiedDTO`.
2. **SignalDB (Database Layer)**: Lưu trữ lịch sử kết quả mở thưởng 27 giải miền Bắc, 18 giải miền Trung/Nam, nhật ký dự báo và đối soát Hit/Miss tự động.
:::

---

## 📱 2. Phân Hệ Telegram Bot Subsystem (`src/telegram_bot/`)

### 2.1. Webhook Router (`router.py`)

Prefix: `/api/v1/telegram`

#### `POST /{bot_token}/webhook`
* **Mô tả**: Endpoint tiếp nhận Webhook từ máy chủ Telegram. Xử lý bất đồng bộ qua `BackgroundTasks` nhằm phản hồi `HTTP 200 OK` tức thì (<50ms), chống timeout webhook.
* **Headers**: `Content-Type: application/json`
* **Path Parameters**:
  - `bot_token` (*str*): Token của bot để định tuyến đúng instance từ `BotRegistry`.
* **Payload**: `Telegram Update` (chuẩn aiogram v3).

#### `POST /broadcast`
* **Mô tả**: Gửi thông báo tín hiệu giao dịch, phân bổ danh mục hoặc cảnh báo rủi ro hàng loạt tới danh sách `telegram_id` hoặc kênh chỉ định.
* **Payload (`BroadcastPayload`)**:
  ```json
  {
    "bot_token": "YOUR_BOT_TOKEN",
    "chat_ids": [123456789, 987654321],
    "text": "🎯 <b>[ĐỊNH SỐ] TÍN HIỆU PHÂN BỔ VỐN 2026-09-04</b>\n- Mode: BALANCED (1.0x)\n- Tỷ lệ vốn: 8.5%",
    "parse_mode": "HTML",
    "disable_notification": false
  }
  ```

---

### 2.2. Lớp Xử Lý Thông Điệp (`handlers.py`)

#### `start_command_handler()`
* **Mô tả**: Tiếp nhận lệnh `/start` hỗ trợ Deep Linking (`t.me/Bot?start=UUID`).
* **Quy trình**:
  1. Trích xuất `uuid_payload` từ tham số lệnh.
  2. Gọi `HostAppInterface.on_account_link(telegram_id, uuid_payload)`.
  3. Ghi nhớ phiên liên kết vào `CacheBackend` (`session:{telegram_id}`).
  4. Trả về thông điệp chào mừng kèm số dư và trạng thái kích hoạt.

#### `general_message_handler()`
* **Mô tả**: Bộ lọc thông điệp văn bản tự do, làm sạch XSS/tiêm mã độc, chuẩn hóa thành đối tượng truyền thông `UnifiedDTO` để chuyển tiếp vào LLM hoặc Trading Engine.

---

### 2.3. Cấu Trúc Dữ Liệu Cốt Lõi (`schemas.py`)

```python
class UnifiedDTO(BaseModel):
    user_id: str                   # Định danh người dùng phía ứng dụng
    telegram_id: int               # Telegram User ID
    message_type: MessageType      # TEXT, COMMAND, CALLBACK_QUERY
    text: str                      # Nội dung đã qua kiểm duyệt XSS
    timestamp: datetime            # Thời điểm phát sinh sự kiện
    metadata: Dict[str, Any]       # Ngữ cảnh luồng hội thoại & cờ đặc quyền
```

---

## 🗄️ 3. Phân Hệ Cơ Sở Dữ Liệu SignalDB (`src/data/database.py`)

Hệ thống sử dụng SQLite cấu hình **WAL Mode (Write-Ahead Logging)** để đảm bảo khả năng đọc/ghi đồng thời với độ trễ cực thấp.

### 3.1. Bảng Dữ Liệu Mở Thưởng Miền Bắc (`DailyDraw`)
```python
class DailyDraw(Base):
    __tablename__ = 'daily_draws'
    
    date = Column(String, primary_key=True)   # Định dạng YYYY-MM-DD
    special_prize = Column(String)            # Giải đặc biệt (VD: "52879")
    first_prize = Column(String)              # Giải nhất (VD: "14890")
    all_prizes = Column(Text)                 # JSON string chứa đủ 27 giải
    metadata_json = Column(Text)              # Can Chi, Ngũ Hành, Quẻ Dịch
    created_at = Column(DateTime)
```
* **Phương thức quan trọng**:
  - `get_all_prizes() -> List[str] / Dict`: Trích xuất toàn bộ 27 giải thưởng để đối soát bội số Hit. Được `AAllocatorTrainer._build_real_preds_cache()` và `simulate_single_day()` sử dụng trực tiếp.

### 3.2. Bảng Lịch Sử Dự Báo (`Prediction`)
```python
class Prediction(Base):
    __tablename__ = 'predictions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String)                     # Ngày phát tín hiệu
    hexagram_main = Column(String)            # Quẻ Chủ
    hexagram_mutual = Column(String)          # Quẻ Hỗ
    hexagram_changed = Column(String)         # Quẻ Biến
    predicted_numbers = Column(String)        # Chuỗi số khuyến nghị ("68,79,12")
    stream_name = Column(String)              # Tên stream phát sinh tín hiệu
    allocated_stake = Column(Float)           # Số tiền Allocate phân bổ
    actual_hit_count = Column(Integer)        # Số nháy Hit thực tế
    net_pnl = Column(Float)                   # Lợi nhuận ròng thực tế
```

---

## 🔗 4. Liên Kết Chéo (Internal Links)
1. [`system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) — Kiến trúc tổng quan hệ thống Định Số.
2. [`trainers-allocator-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/trainers-allocator-api.md) — Tài liệu API Trainers & Allocators.
3. [`knowledge-base.md`](file:///e:/GrowMindset/Dinh%20so/docs/knowledge-base.md) — Trung tâm tra cứu tri thức kỹ thuật Master.
