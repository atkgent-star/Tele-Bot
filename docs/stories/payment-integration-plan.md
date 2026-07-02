---
title: "Payment Integration Upgrade Plan"
type: "feature-plan"
status: "proposed"
target_version: "v1.2.0"
---

# Kế Hoạch Nâng Cấp: Tích Hợp Native Telegram Payment

## 1. Thực Trạng Hiện Tại (Current Status)
- **Reusable Telegram Bot Module (v1.1.0)** đang hoạt động ổn định ở phase Release. Bot đóng vai trò tiếp nhận tin nhắn, chuyển đổi thành `UnifiedDTO` và xử lý stream/callback qua `HostAppInterface`.
- **Payment / Credit Management**: Hoàn toàn **chưa có code xử lý payment**. Quản lý số dư và tính tiền đang bị phó mặc 100% cho Host App giải quyết thông qua lệnh hoặc luồng ngoài (VD: nhắn tin lệnh `/buy` rồi Host App tự trừ tiền trong DB nội bộ nếu đủ số dư).
- **Vấn đề**: Không tận dụng được UI thanh toán Native rất chuyên nghiệp của Telegram (hỗ trợ hiển thị Hóa đơn, nút Thanh toán, nạp Telegram Stars, hoặc cà thẻ qua Stripe).

## 2. Phương Án Nâng Cấp (Upgrade Solution)
Xây dựng mô hình **Payment Adapter Bridge**.
Bot Module không lưu số dư, không giữ giỏ hàng. Nhiệm vụ của nó là:
1. Nhận yêu cầu tạo Hóa đơn (Invoice) từ Host App và vẽ lên giao diện Telegram.
2. Bắt sự kiện `PreCheckoutQuery` của Telegram -> Hỏi Host App xem có duyệt hay không.
3. Bắt sự kiện `SuccessfulPayment` của Telegram -> Báo Host App để cộng tiền/nhả hàng.

## 3. Đánh Giá Tác Động (Impact Analysis)
### 3.1. Đối với Bot Module (Không gây phá vỡ)
- **Non-breaking change**: Các Host App cũ không sử dụng Payment sẽ không bị ảnh hưởng. Tuy nhiên, vì `HostAppInterface` thay đổi (thêm hàm `abstractmethod`), các Host App hiện tại sẽ cần cập nhật interface (thêm 2 hàm trống trả về mặc định).

### 3.2. Đối với Host App (Dự án gốc)
- Phải cập nhật class kế thừa `HostAppInterface`.
- Hệ thống thanh toán nội bộ của Host App cần trích xuất mã giao dịch (Payload) và sinh ra `InvoiceDTO` để truyền cho Bot.
- Host App nắm quyền kiểm soát cuối cùng (có quyền Reject giao dịch ở bước Pre-Checkout).

---

## 4. Chi Tiết Thực Hiện (Code-Ready Plan)

### Bước 1: Mở rộng DTO Schemas (`src/telegram_bot/schemas.py`)
Định nghĩa các cục Data trung chuyển giữa Bot và Host App.

```python
from pydantic import BaseModel
from typing import Optional

class InvoiceDTO(BaseModel):
    """Host App gửi DTO này cho Bot để Bot tạo Hóa đơn Telegram"""
    title: str
    description: str
    payload: str  # Mã giao dịch nội bộ của Host App (vd: order_id)
    provider_token: str  # Có thể bỏ trống nếu dùng Telegram Stars
    currency: str  # Vd: "XTR" (Stars) hoặc "VND"
    prices: list[dict] # [{"label": "Giá SP", "amount": 100000}] (Lưu ý: amount nhân 100 với tiền tệ fiat)

class PreCheckoutQueryDTO(BaseModel):
    """Bot gửi DTO này cho Host App để xin phép phê duyệt"""
    telegram_id: int
    payload: str # Mã order_id
    currency: str
    total_amount: int

class SuccessfulPaymentDTO(BaseModel):
    """Bot gửi DTO này cho Host App khi Telegram báo đã trừ tiền"""
    telegram_id: int
    payload: str # Mã order_id
    telegram_payment_charge_id: str
    provider_payment_charge_id: str
```

### Bước 2: Nâng cấp Hợp Đồng Giao Tiếp (`src/telegram_bot/interface.py`)
Bắt buộc Host App phải chuẩn bị sẵn "cửa" để đón luồng thanh toán.

```python
from abc import ABC, abstractmethod

class HostAppInterface(ABC):
    # ... các hàm cũ ...

    @abstractmethod
    async def on_pre_checkout(self, query: PreCheckoutQueryDTO) -> tuple[bool, Optional[str]]:
        """
        Telegram chuẩn bị trừ tiền. Host App kiểm tra xem giỏ hàng/stock còn hợp lệ không?
        Trả về: (True, None) nếu hợp lệ. (False, "Lỗi hết hàng") nếu từ chối.
        """
        return False, "Payment not supported"

    @abstractmethod
    async def on_successful_payment(self, dto: SuccessfulPaymentDTO) -> str:
        """
        Telegram đã trừ tiền thành công. Host App tiến hành cộng Credit / Cấp quyền.
        Trả về: Chuỗi thông báo thành công cho User.
        """
        return "Giao dịch thành công nhưng Host App chưa xử lý."
```

### Bước 3: Thêm Payment Handlers (`src/telegram_bot/handlers.py`)
Code bắt sự kiện từ Telegram API và Circuit Breaker gọi sang Host App.

```python
from aiogram.types import PreCheckoutQuery, Message
from aiogram import F

@bot_router.pre_checkout_query()
async def pre_checkout_handler(
    pre_checkout_query: PreCheckoutQuery,
    host_app: HostAppInterface,
    **kwargs
):
    """Bắt sự kiện User bấm Thanh toán, xin phép Host App"""
    dto = PreCheckoutQueryDTO(
        telegram_id=pre_checkout_query.from_user.id,
        payload=pre_checkout_query.invoice_payload,
        currency=pre_checkout_query.currency,
        total_amount=pre_checkout_query.total_amount
    )
    
    try:
        is_ok, error_msg = await host_app_breaker.call(host_app.on_pre_checkout, dto)
        if is_ok:
            await pre_checkout_query.answer(ok=True)
        else:
            await pre_checkout_query.answer(ok=False, error_message=error_msg or "Giao dịch bị từ chối.")
    except Exception as e:
        await pre_checkout_query.answer(ok=False, error_message="Hệ thống bận, vui lòng thử lại sau.")


@bot_router.message(F.successful_payment)
async def successful_payment_handler(
    message: Message,
    host_app: HostAppInterface,
    **kwargs
):
    """Bắt sự kiện thanh toán thành công (Telegram gửi sau khi tiền bị trừ)"""
    payment_info = message.successful_payment
    dto = SuccessfulPaymentDTO(
        telegram_id=message.from_user.id,
        payload=payment_info.invoice_payload,
        telegram_payment_charge_id=payment_info.telegram_payment_charge_id,
        provider_payment_charge_id=payment_info.provider_payment_charge_id
    )
    
    try:
        response_text = await host_app_breaker.call(host_app.on_successful_payment, dto)
        await message.answer(response_text or "✅ Thanh toán thành công, đơn hàng đang được xử lý.")
    except Exception as e:
        # Nếu lỗi ở bước này, Host App phải đối chiếu cronjob (Idempotency) để bù tiền cho User
        await message.answer("✅ Thanh toán thành công nhưng có độ trễ cập nhật hệ thống. Vui lòng chờ 5 phút.")
```

### Bước 4: Thêm Service gửi Hóa đơn cho Host App gọi
Để Host App có thể yêu cầu Bot vẽ giao diện Hóa đơn lên Telegram.

```python
# src/telegram_bot/services/payment.py
from aiogram import Bot
from ..schemas import InvoiceDTO

async def send_invoice(bot: Bot, chat_id: int, invoice: InvoiceDTO):
    """Hàm Helper cho Host App gọi để gửi Hóa đơn Telegram"""
    await bot.send_invoice(
        chat_id=chat_id,
        title=invoice.title,
        description=invoice.description,
        payload=invoice.payload,
        provider_token=invoice.provider_token,
        currency=invoice.currency,
        prices=invoice.prices
    )
```

## 5. Tóm tắt luồng tích hợp (Integration Flow)
1. User tương tác với Host App (vd: bấm Inline Keyboard "Mua VIP").
2. Host App gọi `send_invoice` thông qua Bot Module, hiển thị Hóa đơn đẹp.
3. User ấn "Pay" trên Telegram.
4. Telegram gọi Webhook `pre_checkout_handler`. Bot hỏi Host App qua `on_pre_checkout`.
5. Telegram trừ tiền User, gọi Webhook `successful_payment_handler`. Bot báo Host App qua `on_successful_payment`.
6. Host App cộng Credit, Bot báo tin nhắn Thành công cho User.
