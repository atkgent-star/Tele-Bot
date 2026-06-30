# Design System & UI Specs: Sprint 5 - Dashboard ML Integration

## 1. Visual Vibe
**Concept**: Cửa sổ Chỉ huy (Command Center). Trader khi nhìn vào Dashboard phải thấy được sự hiện diện của "Trí Tuệ Nhân Tạo" thông qua các thanh Progress Bar (Xác suất) hiển thị màu sắc rõ ràng.

## 2. Component: XGBoost Prediction Card

### 2.1 Anatomy (Cấu trúc thẻ số)
Mỗi số dự đoán (ví dụ: 89) sẽ không chỉ hiển thị số thô như trước, mà đi kèm với **ML Confidence Score Bar** (Thanh mức độ tự tin của AI).

- **Typography**:
  - Number: `48px, Bold, Inter`
  - Score Text: `14px, Medium, Inter`

- **Color Semantics (Semantic Mapping cho ML Score)**:
  - **Super Hot (>85%)**: `#10B981` (Emerald Green) - Báo hiệu tỷ lệ chốt kèo cao.
  - **Warm (65% - 85%)**: `#F59E0B` (Amber Yellow) - Có thể vào tiền vừa phải.
  - **Risky (<65%)**: `#EF4444` (Red) - Lời khuyên nên cẩn trọng, không nên Allocate lớn.

### 2.2 Wireframe UI (Mental Model)
```html
<div class="prediction-card">
  <div class="number">89</div>
  <div class="stats">
    <span>XGBoost Confidence</span>
    <span class="text-green-500">86.2%</span>
  </div>
  <div class="progress-bar-bg w-full bg-gray-200 rounded-full h-2">
    <div class="progress-bar-fill bg-green-500 h-2 rounded-full" style="width: 86.2%"></div>
  </div>
  <div class="reason-text text-sm text-gray-500 mt-2">
    Stat: Dormant Match 15 ngày | Astro: Trực Phù
  </div>
</div>
```

## 3. UI States (Trạng thái giao diện)
- **Loading State (Sự hồi hộp)**: Khi gọi API `/api/predict`, hiển thị hiệu ứng Loading quét lăng kính (Shimmer effect) hoặc ghi chữ *"Đang kích hoạt Động Cơ Suy Luận XGBoost..."* để tăng trải nghiệm cho Trader.
- **Empty State / Error**: Nếu không có X-API-Key (HTTP 401), Dashboard phải bắt lỗi và hiển thị Modal màu đỏ: *"Truy cập bị từ chối: Vui lòng cung cấp API Key hợp lệ."*

## 4. API Key Config Section (Setting)
- Bổ sung một ô input ẩn (type="password") ở góc phải trên cùng Dashboard để User nhập `API_KEY`.
- Nút `[Save Key]`.
- Token này sẽ được dán vào headers của các lệnh `fetch()` sau đó.
