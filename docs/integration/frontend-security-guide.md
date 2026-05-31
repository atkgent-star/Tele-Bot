# Hướng Dẫn Tích Hợp Frontend Security SDK

Tài liệu này hướng dẫn các Frontend Developer của Host App (như AI Trading, Vanly) cách sử dụng bộ công cụ `security-sdk.js` để xây dựng giao diện cấu hình Telegram Bot một cách an toàn nhất theo chuẩn Zero-Trust.

---

## 1. Vấn Đề Bảo Mật (Why?)
Nếu bạn chỉ dùng `<input type="password">` để lưu API Token của Telegram Bot, trình duyệt sẽ rất dễ bị đánh cắp Token thông qua các extension độc hại (như trình duyệt đọc trộm LocalStorage) hoặc thông qua Network tab khi truyền gói tin về Backend.
`TelegramSecuritySDK` cung cấp sẵn 3 lớp phòng vệ.

## 2. Cách Sử Dụng SDK

Copy file `security-sdk.js` từ thư mục `frontend_templates/` vào dự án của bạn và nhúng nó vào trang web:

```html
<script src="path/to/security-sdk.js"></script>
```

### Lớp 1: UI Masking (Che dấu giao diện)
Bất cứ khi nào bạn tải Token từ API về để hiển thị lên màn hình (hoặc sau khi User nhấn Lưu), hãy bọc nó qua hàm `maskSecretKey`.

```javascript
const rawToken = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const safeDisplay = TelegramSecuritySDK.maskSecretKey(rawToken);

console.log(safeDisplay); 
// Output: "1234********WXYZ"

// Hiển thị lên Input
document.getElementById('botInput').value = safeDisplay;
```

### Lớp 2: Transport Encryption (Mã hóa gói tin)
Khi User ấn nút "Lưu Cấu Hình", bạn cần mã hóa Token trước khi gọi hàm `fetch` hay `axios` lên Backend.

```javascript
// 1. Lấy Public Key của Backend (Qua API /api/security/public-key)
const backendPubKey = await fetch('/api/security/public-key').then(r => r.text());

// 2. Mã hóa dữ liệu thật
const encryptedToken = await TelegramSecuritySDK.encryptPayload(rawToken, backendPubKey);

// 3. Gửi cục mã hóa lên server (Người trung gian không thể đọc được)
await axios.post('/api/bot/config', {
    token: encryptedToken // Chứ KHÔNG PHẢI rawToken
});
```

### Lớp 3: Secure Storage (Lưu cache an toàn)
Nếu ứng dụng Frontend là dạng SPA (Single Page Application - React, Vue) và cần giữ Token qua lại giữa các phiên làm việc ngắn, tuyệt đối không dùng `localStorage.setItem('bot_token', rawToken)`.

Hãy dùng:
```javascript
// Lưu an toàn
TelegramSecuritySDK.secureStore.set("active_bot", rawToken);

// Lấy ra dùng
const token = TelegramSecuritySDK.secureStore.get("active_bot");
```

## 3. Template Giao Diện Sẵn Có
Bạn có thể tham khảo file `bot-settings.html` đi kèm. Nó đã được dựng sẵn bằng Tailwind CSS, với đầy đủ các sự kiện click, nút Show/Hide mật khẩu và gọi SDK. Bạn chỉ việc mở lên và Copy HTML/JS sang framework (React/NextJS) của bạn là chạy được.
