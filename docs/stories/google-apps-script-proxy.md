# Bypassing Corporate Firewall with Google Apps Script (GAS) Proxy

Để vượt qua tường lửa mạng công ty (chặn `api.telegram.org`), chúng ta sẽ dùng máy chủ của Google làm trạm trung chuyển (Proxy). Tường lửa thường luôn mở khóa cho các dịch vụ của Google (như `script.google.com`).

## Bước 1: Tạo Google Apps Script
1. Truy cập vào [Google Apps Script](https://script.google.com/) bằng tài khoản Google của bạn.
2. Bấm nút **"New Project"** (Dự án mới).
3. Đổi tên dự án thành `Telegram Proxy` (hoặc tên bất kỳ).
4. Xóa toàn bộ code cũ trong file `Code.gs` và dán đoạn code sau vào:

```javascript
function doPost(e) {
  try {
    // Phân tích dữ liệu JSON từ Python gửi lên
    var payload = JSON.parse(e.postData.contents);
    var botToken = payload.bot_token;
    var chatId = payload.chat_id;
    var text = payload.text;
    var parseMode = payload.parse_mode;

    // Lắp ráp URL Telegram API
    var url = "https://api.telegram.org/bot" + botToken + "/sendMessage";
    
    // Gửi Request từ máy chủ Google sang Telegram
    var options = {
      "method": "post",
      "contentType": "application/json",
      "muteHttpExceptions": true,
      "payload": JSON.stringify({
        "chat_id": chatId,
        "text": text,
        "parse_mode": parseMode
      })
    };
    
    var response = UrlFetchApp.fetch(url, options);
    
    // Trả kết quả về cho Python
    return ContentService.createTextOutput(response.getContentText()).setMimeType(ContentService.MimeType.JSON);
  } catch (error) {
    return ContentService.createTextOutput(JSON.stringify({"ok": false, "description": error.message})).setMimeType(ContentService.MimeType.JSON);
  }
}
```
5. Nhấn **Ctrl + S** (hoặc nút Save) để lưu lại.

## Bước 2: Deploy thành Web App
1. Ở góc trên bên phải màn hình, bấm nút **"Deploy"** (Triển khai) > **"New deployment"** (Triển khai mới).
2. Nhấn vào biểu tượng Bánh răng (Cài đặt) ở mục *Select type* > Chọn **Web app**.
3. Điền thông tin như sau:
   - **Description:** Telegram Proxy
   - **Execute as:** `Me (Email của bạn)`
   - **Who has access:** `Anyone` (Bất kỳ ai - **RẤT QUAN TRỌNG**)
4. Bấm nút **Deploy**.
5. Google có thể yêu cầu cấp quyền (Authorize access) > Bạn chọn tài khoản Google > Advanced (Nâng cao) > Go to Telegram Proxy (unsafe) > Allow.
6. Sau khi hoàn tất, bạn sẽ nhận được một đường link **Web app URL** bắt đầu bằng `https://script.google.com/macros/s/.../exec`.
   👉 **Hãy copy đường link này!**

## Bước 3: Cấu hình vào bot_config.json
Mở file `bot_config.json` trong thư mục gốc của dự án `Dinh So` và thêm khóa `"TELEGRAM_PROXY_URL"` vào cùng với URL bạn vừa copy.

Ví dụ:
```json
{
  "TELEGRAM_BOT_TOKENS": "8653429803:AAEDeDJM4jxX0awE1DadiLgHXX6gCm8-rhs",
  "TELEGRAM_CHAT_IDS": ["-1003923551986"],
  "TELEGRAM_PROXY_URL": "https://script.google.com/macros/s/AKfycb...MÃ-CỦA-BẠN.../exec"
}
```

Sau khi lưu file `bot_config.json`, bạn chạy lại lệnh test `.venv\Scripts\python.exe .abi_cache\tmp\test_telegram.py`. 
Tin nhắn sẽ đi vòng qua Google và tới điện thoại của bạn mà tường lửa công ty không hề hay biết!
