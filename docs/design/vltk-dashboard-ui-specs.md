# UI Specifications: VLTK Meta-Learner Dashboard

## 1. Tổng Quan
Hệ thống Dinh So đã có Frontend React/Vite (Control Center). Phân hệ VLTK Meta-Learner sẽ được nhúng thành một Route/Tab mới (`/vltk-signals`).

**Mục tiêu UI:** Hiển thị trực quan quá trình giao tập (Intersection) của 5 luồng năng lượng và kết luận của Meta-Learner, giúp User đọc hiểu nhanh các tín hiệu phức tạp.

---

## 2. Design System & Theme Hợp Nhất
Giữ nguyên hệ thống Design System hiện tại của Control Center (Dark Mode mặc định, Tailwind CSS).
Bổ sung **Semantic Colors cho 5 Engines**:
- **MH-FB (Mai Hoa):** `text-purple-400 bg-purple-900/20` (Năng lượng Dịch Lý)
- **NUM-FB (Thần Số):** `text-blue-400 bg-blue-900/20` (Tính toán Logic)
- **WX-FB (Ngũ Hành):** `text-emerald-400 bg-emerald-900/20` (Sinh khắc)
- **IC-FB (Kinh Dịch):** `text-amber-400 bg-amber-900/20` (6 Hào biến)
- **LS-FB (Lạc Thư):** `text-rose-400 bg-rose-900/20` (Ma trận Năng lượng)

---

## 3. UI Components Chi Tiết

### 3.1. Seed Indicator (Hiển thị Hạt Giống)
- **Vị trí:** Header của VLTK Dashboard.
- **Anatomy:** 
  - Text nhỏ: "Tín hiệu Lõi T-1 (Ngày DD/MM/YYYY)"
  - 5 Ô vuông (Boxes) hiển thị 5 con số của Giải ĐB.
  - Hiệu ứng (Pulse/Glow) để thể hiện đây là dữ liệu nguồn nuôi toàn bộ Engine.

### 3.2. Base Generators Grid (Khối Năng Lượng Độc Lập)
- **Layout:** CSS Grid (1 cột trên mobile, 5 cột trên Desktop).
- **Component Anatomy (Cho mỗi Engine Card):**
  - **Header:** Tên Engine + Icon tương ứng.
  - **Body:** Danh sách các số được dự báo (Tập tín hiệu nháp).
  - **Footer:** Ghi chú biến số (VD: Ngũ Hành Dominant là Thổ, Tổng Core là 9).

### 3.3. Meta-Learner Referee (Bảng Trọng Tài AI)
- **Layout:** Data Table.
- **Cột:**
  - `Signal (Số)`
  - `Support Engines` (Hiển thị dạng Tag/Badge các Engine ủng hộ, VD: `[MH, NUM, LS]`)
  - `Confidence Score` (Progress Bar, màu xanh lá nếu > 70%, vàng nếu 50-70%, xám nếu < 50%).
  - `Action` (Label: BET / OBSERVE).

### 3.4. Portfolio Combinatorics (Rổ Vị Thế)
- **Layout:** 3 Cards chia làm 3 cột (Match / Top / Combo).
- **Match / Top Card:** Liệt kê các số có tỷ lệ ăn cao.
- **Combo Card (CB2/CB3):**
  - Hiển thị các cặp số ghép với nhau.
  - **Gauge Chart nhỏ:** Hiển thị Fractional Kelly Allocation (VD: "Top xuất phân bổ: 5% Vốn").
