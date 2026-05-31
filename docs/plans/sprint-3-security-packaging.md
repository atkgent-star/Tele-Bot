# Sprint 3: Zero-Trust Security & Foundation Packaging

**Mục tiêu (Goal)**: Nâng cấp Telegram Bot Module từ một thư viện nội bộ thành một "Core Foundation Module" (Product-in-a-Box) có thể dễ dàng phân phối và nhúng vào bất kỳ dự án Host App nào với tiêu chuẩn bảo mật cao nhất (Zero-Trust).

**Trạng thái**: Đang thực hiện (In Progress)
**Ngày bắt đầu**: 2026-05-31

---

## 1. Localized PRD (Yêu cầu sản phẩm cho Sprint 3)

### Vấn đề hiện tại (Problem Statement)
1. **Thiếu tính độc lập**: Khi copy module sang dự án khác (như Định Số), Developer không biết bắt đầu từ đâu vì thiếu `README.md` và các hướng dẫn tích hợp chi tiết.
2. **Lỗ hổng bảo mật rủi ro cao**: Các API Key và Bot Token chưa có quy chuẩn bảo mật rõ ràng. Nếu Frontend lưu trữ Key này dạng Plaintext, nguy cơ rò rỉ dữ liệu là cực lớn.
3. **Thiếu cơ chế Fail-fast**: Nếu Host App quên khai báo `TELEGRAM_BOT_TOKENS`, bot sẽ chết im lặng thay vì báo lỗi rõ ràng.

### Yêu cầu tính năng (Features to Build)
- **F1 (Zero-Trust Architecture)**: Triển khai cơ chế bảo mật 3 lớp (UI Masking → Payload Encryption → Server Vault) dưới dạng code SDK sẵn sàng dùng.
- **F2 (Developer Experience - DevEx)**: Cung cấp `README.md` chuẩn SDK, `CHANGELOG.md`, và `.env.example`.
- **F3 (Config Validation)**: Hệ thống tự động quét và validate các biến môi trường lúc khởi động. Nếu thiếu, văng lỗi `MissingConfigurationError`.
- **F4 (Frontend Settings Template)**: Cung cấp bộ mẫu Frontend (HTML/JS) để Host App có sẵn giao diện cấu hình và đấu nối Telegram Bot (nhập Token, xem trạng thái kết nối, quản lý Webhook). Bộ mẫu này bao gồm sẵn cơ chế 3 lớp bảo vệ Key.

---

## 2. Localized Design & Architecture (Thiết kế kỹ thuật Sprint 3)

### 2.1 Config Validator (Pydantic Settings)
Tạo file `src/telegram_bot/config.py`:
```python
from pydantic_settings import BaseSettings
from typing import List

class BotConfig(BaseSettings):
    telegram_bot_tokens: str
    telegram_secret_key: str = ""
    
    def get_token_list(self) -> List[str]:
        return [t.strip() for t in self.telegram_bot_tokens.split(",") if t.strip()]

# Khởi tạo instance global
settings = BotConfig()
```
*Tác dụng*: Đảm bảo mọi biến môi trường đều đúng kiểu dữ liệu. Chặn đứng ứng dụng (Fail-fast) nếu thiếu biến bắt buộc.

### 2.2 Cơ Chế 3 Lớp Bảo Vệ Secret Keys (3-Layer Security)

**Lớp 1 — UI Masking (Che dấu trên giao diện)**
- Khi hiển thị API Key / Bot Token trên UI, chỉ cho phép hiện 4 ký tự đầu + 4 ký tự cuối.
- Ví dụ: `7890:AAF...Hx4Q` thay vì hiện toàn bộ Token.
- Hàm: `maskSecretKey(key)` → ngăn rò rỉ qua Screenshot, chia sẻ màn hình, extension đọc trộm.

**Lớp 2 — Transport Encryption (Mã hóa gói tin khi gửi đi)**
- Dù đã có HTTPS (TLS), payload chứa Key vẫn được mã hóa thêm một lớp (Defense in Depth).
- Cơ chế: Frontend dùng Public Key (RSA) nhận từ Backend để encrypt. Chỉ Backend giữ Private Key mới giải mã được.
- Hàm: `encryptPayload(data, publicKey)` → dữ liệu trên Network Tab trình duyệt chỉ là chuỗi vô nghĩa.

**Lớp 3 — Secure Local Storage (Lưu trữ tạm an toàn trên Browser)**
- **Cấm** lưu Key dạng Plaintext vào `localStorage`.
- Sử dụng Web Crypto API (AES-GCM) để mã hóa trước khi lưu.
- Key giải mã bắt nguồn từ Master PIN của User hoặc mã sinh ngẫu nhiên từ Backend.
- Hàm: `secureStore.set(key, value)` / `secureStore.get(key)` → tự động encrypt/decrypt.

### 2.3 Frontend Settings Template (Bộ mẫu giao diện cấu hình)
Cung cấp sẵn file `src/telegram_bot/frontend_templates/bot-settings.html` chứa:
- **Giao diện nhập Bot Token**: Input field có Masking tự động + nút Show/Hide.
- **Giao diện kiểm tra kết nối**: Nút "Test Connection" gọi API Telegram `getMe` qua Backend proxy.
- **Bảng trạng thái**: Hiển thị danh sách Bot đã đăng ký, trạng thái Webhook, số lượng user.
- **Security SDK (JS)**: File `security-sdk.js` đóng gói sẵn 3 hàm `maskSecretKey()`, `encryptPayload()`, `secureStore`.

Host App chỉ cần copy thư mục `frontend_templates/` và custom lại CSS cho phù hợp.

---

## 3. Implementation Plan (Kế hoạch thực thi)

Tiến trình được chia thành 2 Phase chính:

### Phase 1: Security & Documentations (Đang làm)
- [x] Cập nhật PRD tổng (`prd.md`) — Thêm NFR-S03, NFR-S04.
- [x] Cập nhật System Design tổng (`system-design.md`) — Thêm ADR-007.
- [x] Cập nhật Technical Risks (`technical-risks.md`) — Thêm R6.
- [ ] Viết `docs/integration/customization-guide.md` (Hướng dẫn override logic cho Dev dự án khác).
- [ ] Viết `docs/integration/troubleshooting.md` (FAQ rớt mạng, lỗi 429).
- [ ] Bổ sung cơ chế Polling vào `integration-guide.md`.

### Phase 2: Frontend Security SDK & Templates
- [ ] Tạo `src/telegram_bot/frontend_templates/security-sdk.js` (3-Layer Security: Masking + Encrypt + SecureStore).
- [ ] Tạo `src/telegram_bot/frontend_templates/bot-settings.html` (Giao diện cấu hình mẫu).
- [ ] Viết `docs/integration/frontend-security-guide.md` (Hướng dẫn sử dụng Frontend SDK).

### Phase 3: Code Implementation & Packaging
- [ ] Tạo file `src/telegram_bot/config.py` (Config Validator).
- [ ] Cập nhật `src/telegram_bot/__init__.py` thêm `__version__ = "1.1.0"`.
- [ ] Viết file `src/telegram_bot/README.md` (Chuẩn SDK Quickstart).
- [ ] Tạo file `CHANGELOG.md` để ghi nhận các Release.
- [ ] Viết Smoke Test trong `tests/smoke/test_module.py`.

---

## 4. Release Notes (Dành cho các dự án tích hợp)
*(Phần này sẽ được copy vào CHANGELOG.md khi kết thúc Sprint)*

**Phiên bản: v1.1.0 (Core Foundation Update)**
- 🚀 **Bổ sung Config Validator**: Bot sẽ cảnh báo lỗi rõ ràng nếu thiếu biến môi trường.
- 🛡️ **Zero-Trust Security SDK**: Đóng gói sẵn `security-sdk.js` với 3 lớp bảo vệ (UI Masking, Payload Encryption, Secure Storage). Host App chỉ cần import và gọi hàm.
- 🖥️ **Frontend Settings Template**: Bộ mẫu giao diện HTML/JS để cấu hình Bot Token, kiểm tra kết nối, quản lý Webhook. Copy & customize ngay.
- 📚 **DevEx Kit**: Bổ sung `README.md`, `customization-guide.md`, `troubleshooting.md` và `frontend-security-guide.md` giúp thời gian tích hợp vào dự án mới giảm xuống dưới 5 phút.
