# Sprint 20 - Kế Hoạch Thiết Kế Frontend Dashboard (Swarm Architecture M1-M7)

Mục tiêu của Sprint 20 là đưa toàn bộ hệ sinh thái Multi-Agent Swarm (M1 đến M7) lên Frontend Dashboard (React/Vite) để người dùng có thể giám sát theo thời gian thực (Real-time XAI & Monitoring), tránh tình trạng hộp đen (Blackbox).

## User Review Required

> [!IMPORTANT]
> - **Cấu trúc Tab Hệ thống**: Top xuất thiết kế Dashboard bao gồm các phân khu chính:
>   - **Base Swarm (M1-M3)**: Giám sát hàng ngàn Agents, Leaderboard và quá trình lai ghép/đào thải.
>   - **Meta-Learner & Allocation (M4)**: Trạng thái phân bổ vốn và quyết định chốt số cuối cùng.
>   - **Defensive Guards (M5, M6, M7)**: Bảng điều khiển riêng cho Hệ thống phòng vệ.
> - Xin ý kiến xác nhận từ User về cấu trúc phân khu này trước khi bắt đầu code giao diện.

## Open Questions & Backend API Gaps

> [!WARNING]
> **CẢNH BÁO LỖ HỔNG KIẾN TRÚC (API GAPS)**: Sau khi đối chiếu với `src/dinhso_engine.py`, hiện tại Backend **chưa có các API endpoints** phục vụ cho Frontend M1-M7. Đây là P1 Tech Debt cần giải quyết song song:
>
> 1. **Thiếu API cho M5 (Regime Detector)**: Chưa có endpoint trả về trạng thái thị trường (Trending/Ranging/Chaos) và toạ độ các cụm HMM/GMM cluster.
> 2. **Thiếu API cho M6 (Walk-Forward Calibrator)**: Chưa có endpoint trả về `Historical Window Matrix` (Heatmap Lookback Window) từ `m6_prewarm_state.pkl`.
> 3. **Thiếu API cho M7 (Circuit Breaker)**: Chưa có endpoint trả về Điểm dị biệt (Anomaly Score) từ Isolation Forest và cờ `lockdown_mode`.
> 4. **Thiếu API XAI & PRUDEX (M1-M3)**: Endpoint `/api/predictions/latest` và `/api/grading/daily` hiện tại chỉ trả về số liệu cơ bản, chưa trả về mảng 5 trục PRUDEX và Feature Importance (XAI) của từng Champion.
> 5. **Thiếu API Swarm Graveyard**: Chưa có endpoint đọc từ `graveyard.json` hoặc DB để hiển thị danh sách Agent bị tiêu diệt / đang ngủ đông.
>
> **Giải pháp Top xuất (Workaround)**: Trong lúc chờ Backend bổ sung các API này, Frontend sẽ tạo cấu trúc Mock Data (dữ liệu giả lập) để xây dựng trọn vẹn khung giao diện (UI) và hiệu ứng chuyển cảnh trước.
> **LƯU Ý QUAN TRỌNG TỪ USER**: Tất cả các khu vực/component đang sử dụng Mock Data **bắt buộc phải có một Badge hoặc cảnh báo rõ ràng (VD: 🟡 MOCK DATA MODE)** ngay trên giao diện để tránh việc User hiểu nhầm đó là số liệu thực tế đang chạy ở backend.

## Proposed Changes

---

### Cấu trúc Frontend Components (M1 - M7)

#### 1. M1, M2, M3: Base Swarm Monitor & Leaderboard
*Giám sát quần thể Agent cơ sở (Thống kê & VLTK)*
- **[MODIFY] `src/frontend_app/src/components/Leaderboard.jsx`**:
  - Tích hợp **Prudex Radar Chart** (sử dụng thư viện `recharts`) để hiển thị 5 trục sức mạnh của từng Champion Model (Lợi nhuận, Rủi ro, Độ ổn định, Kháng Drawdown, Khả năng mở rộng).
  - Tích hợp **XAI Report Card** (Explainable AI) dạng thẻ khi Expand Row: Giải thích vì sao Agent lại dự báo con số đó (Ví dụ: Feature quan trọng nhất là "Nhịp loto rơi").
- **[NEW] `src/frontend_app/src/components/SwarmGraveyard.jsx`**:
  - Giao diện giám sát quá trình **Dynamic Agent Lifecycle**: Hiển thị danh sách Agent đang thử việc (Probation), ngủ đông (Hibernation) hoặc đã bị đào thải (Zombie/Graveyard).

#### 2. M4: Meta-Learner & Drawdown Protector
*Giám sát Quyết định Cuối cùng (Final Output)*
- **[NEW] `src/frontend_app/src/components/M4MetaLearner.jsx`**:
  - Hiển thị tỷ trọng phân bổ vốn (Portfolio Allocation) dựa trên Fractional Kelly.
  - Trạng thái **Drawdown Protector**: Hiển thị cảnh báo nếu M4 quyết định cắt giảm Volume xuống 30% do thua liên tiếp.

#### 3. M5: Regime Detector
*Phân loại Trạng thái Thị trường*
- **[NEW] `src/frontend_app/src/components/M5RegimeMonitor.jsx`**:
  - Biểu đồ trạng thái thị trường hiện tại: **Trending** (Xanh lá), **Ranging** (Vàng), hoặc **Chaos** (Đỏ).
  - Hiển thị các cụm Cluster từ mô hình HMM/GMM.

#### 4. M6: Walk-Forward Calibrator
*Giám sát Cửa sổ thời gian (Window Size)*
- **[NEW] `src/frontend_app/src/components/M6CalibrationMatrix.jsx`**:
  - Biểu đồ Heatmap (hoặc bảng theo dõi) hiển thị `Historical Window Matrix`.
  - Giám sát độ dài Window (Lookback period) tối ưu hiện tại (VD: 60 ngày, 90 ngày) mà hệ thống đang sử dụng để train.

#### 5. M7: Circuit Breaker
*Hệ thống Cầu dao khẩn cấp (Anomaly Detection)*
- **[NEW] `src/frontend_app/src/components/M7CircuitBreaker.jsx`**:
  - Hiển thị Anomaly Score (Điểm dị biệt) từ mô hình Isolation Forest bằng Gauge Chart (Biểu đồ đồng hồ).
  - Trạng thái **Lockdown Mode**: Đèn cảnh báo đỏ nhấp nháy toàn màn hình nếu phát hiện gian lận lồng cầu hoặc dị biệt thống kê lớn.

### Tích hợp với Hệ thống Frontend hiện tại (Architecture Integration)

Hệ thống Frontend cũ (`App.jsx`) đang có 6 Tabs (Overview, Streams, Leaderboard, VLTK Oracle, Grading, Config). Phương án tích hợp các module mới như sau:

1. **Tab `Overview` (Mini-Widgets)**
   - Không phá vỡ layout cũ. Bổ sung một dải (Banner/Widgets) ở ngay sát thanh Header để hiển thị **M5 Regime Status** (VD: 🟢 Trending) và **M7 Circuit Breaker Status** (VD: 🛡️ Safe).

2. **Tab `Leaderboard` (Nâng cấp sức mạnh hiển thị)**
   - **Thay đổi UX**: Mỗi dòng (row) của Champion Model sẽ có nút "Expand" (Mở rộng).
   - Khi Expand, giao diện sẽ thả xuống (Accordion) hoặc bật Modal chứa:
     - **Radar Chart PRUDEX** (Mức độ hoàn hảo của Model theo 5 trục).
     - **XAI Report** (Lý do chọn số, Feature quan trọng nhất).

3. **Tab `VLTK Oracle` 👉 Đổi tên thành `Swarm Oracle (M4)`**
   - Tái cấu trúc thành bảng điều khiển của **Meta-Learner (M4)**.
   - Hiển thị tỷ lệ chia vốn (Fractional Kelly Allocation).
   - Trạng thái của Drawdown Protector (Volume 100% hay bị cắt giảm còn 30%).

4. **[NEW] Tab `Defensive Guards` (M5, M6, M7)**
   - Tạo tab mới dành riêng cho Quản trị Rủi ro chuyên sâu.
   - Hiển thị toàn màn hình các biểu đồ phức tạp: M6 Calibration Heatmap, Isolation Forest Anomaly Score (M7), và HMM/GMM Cluster Visualization (M5).

5. **[NEW] Tab `Swarm Graveyard` (M1, M2, M3 Lifecycle)**
   - Nơi quản lý các Agent không nằm trong Top Leaderboard.
   - Theo dõi các Agent đang thử việc (Probation), ngủ đông (Hibernation) hoặc đã bị tiêu diệt (Zombie/Graveyard).

6. **Cập nhật `App.jsx` (Navigation & Theme)**
   - Bổ sung Icon (`ShieldAlert`, `Radar`, `BrainCircuit`) từ `lucide-react`.
   - Áp dụng các hiệu ứng **Rich Aesthetics** (Glow đỏ khi M7 Triggered, Glassmorphism cho thẻ báo cáo) bám sát tông màu Dark Mode (`#121214`).

## Verification Plan

### Automated Tests
- Chạy `npm run lint` kiểm tra chuẩn cú pháp ESLint của React & TailwindCSS.
- Chạy `npm run build` để xác nhận ứng dụng có thể biên dịch ra thư mục `dist` thành công.

### Manual Verification
- Chạy `npm run dev` để kiểm tra hiển thị Dashboard trên Localhost.
- Test tương tác (Hover, Expand Row) để xác minh XAI Report và PRUDEX Radar Chart hoạt động trơn tru.
- Giả lập (Mock) trạng thái báo động từ M7 để xem hệ thống có hiển thị đúng giao diện Lockdown (Đỏ cảnh báo) hay không.
- Đảm bảo thiết kế đáp ứng đúng tiêu chí UX cao cấp (Premium).
