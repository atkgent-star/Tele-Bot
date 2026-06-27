# E2E Test: DestinyQuant Dashboard Control Center
BASE_URL: http://localhost:5174
VERSION: 1.0.0

## TC-001: [Telegram Config] Lưu cấu hình Bot thành công
1. Navigate to /
2. Nhập "123456789:NEWTOKEN" vào trường "Bot Token"
3. Nhập "-100111222" vào trường "Broadcast Chat IDs"
4. Bấm phím Enter hoặc click dấu Plus để thêm Chat ID vào mảng
5. Click nút "Save & Restart Polling"
6. Verify that thông báo Alert "Đã lưu cấu hình Bot và khởi động lại luồng Telegram!" hiển thị thành công

## TC-002: [Settings] Cập nhật Cron Job và Payout
1. Navigate to /
2. Chọn giờ "18:35" trong trường "Daily Evolution Trigger (Setup Giờ)"
3. Chọn Tab Region "MB"
4. Nhập giá trị "80" vào trường "De Payout"
5. Click nút "Save System Settings & Payout Weights"
6. Verify that thông báo Alert "Đã lưu cấu hình Hệ thống và Payout cho miền MB!" xuất hiện

## TC-003: [Scraper Trigger] Kích hoạt tiến trình cào số
1. Navigate to /
2. Tìm panel "Scrape Engine Control"
3. Nhập "30" vào trường "Time Horizon (Days)"
4. Click nút "Kích Hoạt Cào Số (Bulk Scrape)"
5. Verify that thông báo Alert "Đã kích hoạt cào số (Scraper)" xuất hiện
6. Quan sát bảng Live Logs (Terminal UI bên dưới)
7. Verify that dòng log "INFO: Bắt đầu cào 30 ngày cho miền ALL..." xuất hiện trong Terminal

## TC-004: [Grading System] Chấm điểm tự động
1. Navigate to /
2. Cuộn xuống panel "Bảng Chấm Điểm Kết Quả Thực Tế"
3. Chọn ngày hôm nay trên Date Picker
4. Click nút "Chấm Điểm Tự Động"
5. Verify that thông báo Alert "Tiến trình chấm điểm thực tế ngày... đang chạy ngầm" xuất hiện
6. Verify that sau 2 giây bảng tự động load lại và hiển thị Net PnL (chữ màu xanh hoặc màu đỏ)
