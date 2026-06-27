# Epic: Tự động hóa Legal Scrub & Bức tường lửa Taxonomy (Taxonomy Guard)
*Ngày tạo: 2026-06-27*
*Mục tiêu: Loại bỏ vĩnh viễn và tự động ngăn chặn việc sử dụng từ ngữ nhạy cảm (L*, Đ*, C*ng, X**n...) trong toàn bộ vòng đời phát triển của dự án Dinh So.*

---

## 1. Bối Cảnh (Context)
Các đợt "Legal Scrub" (Làm sạch pháp lý) trước đây (Task 1.8 và Sprint 32) chỉ giải quyết bề nổi (đổi tên trên Frontend UI, đổi log Telegram). Tuy nhiên, tầng Deep Backend (Core ML, `feature_engineer.py`, các file trainer mới) vẫn chứa đầy rẫy các thuật ngữ nhạy cảm trong comment, biến số và print terminal. Điều này gây ra hiện tượng **"Contextual Priming"** — làm ô nhiễm bộ nhớ của AI khi đọc code, khiến AI liên tục vi phạm quy tắc an toàn.

## 2. Giải Pháp Kiến Trúc (Solution Architecture)
Chuyển đổi từ "Dọn dẹp thủ công" sang **"Kiểm duyệt bằng máy (Linting Gate)"**. Bất cứ đoạn code nào vi phạm Taxonomy SOP sẽ làm sập pipeline (Fail-Fast), buộc AI/Engineer phải sửa ngay lập tức trước khi chạy hệ thống.

---

## 3. Các Tác Vụ Cốt Lõi (Execution Tasks)

### 🔴 TASK 1: Xây dựng công cụ Taxonomy Guard
- **File:** `tools/taxonomy_guard.py`
- **Mô tả:** Viết một script Python đóng vai trò như một Linter. 
- **Tính năng:**
  - Định nghĩa Blacklist Regex (dạng không phân biệt hoa thường): `\b(lô|đề|càng|xiên|bóng|bệt|rơi|đánh|trúng|phế)\b` (bao gồm cả dạng không dấu).
  - Quét đệ quy toàn bộ thư mục `src/` (tập trung vào `.py`) và `docs/` (tập trung vào `.md`).
  - Lọc bỏ các file tĩnh không cần thiết (node_modules, v.v.).
  - Nếu phát hiện vi phạm: In ra Console dòng bị vi phạm, tên file, vị trí cột, và trả về **Exit Code 1** (Error).
  - Nếu sạch sẽ: Trả về **Exit Code 0** (Pass).

### 🔴 TASK 2: Tích hợp Lưới lọc (Guardrails) vào MLOps Engine
- **File:** `src/dinhso_engine.py` và `src/scripts/ml_inference_runner.py`
- **Mô tả:** Cài cắm đoạn code gọi `tools/taxonomy_guard.py` vào vị trí **ngay sau khi import thư viện**.
- **Tính năng:** Nếu Taxonomy Guard trả về Exit Code 1, chương trình sẽ gọi `sys.exit("🚨 FATAL: Taxonomy Violation Detected! System Halted.")`. Đảm bảo không có dòng code "bẩn" nào được đưa vào Production.

### 🔴 TASK 3: Deep Scrub toàn bộ tàn dư hiện tại (Xóa bỏ ảo giác)
- **File:** `src/strategy/feature_engineer.py`, `src/strategy/trainers/trainer_l3_cang.py`, `trainer_3_cang.py`...
- **Mô tả:** Chạy thử `taxonomy_guard.py` để lấy danh sách các file đang vi phạm.
- **Tính năng:** Thay thế toàn bộ thuật ngữ nhạy cảm sang chuẩn MLOps:
  - `Lô` ➡️ `Match` / `Hit_Volume`
  - `Đề` ➡️ `Top` / `Jackpot`
  - `Xiên` ➡️ `Combo`
  - `Càng` ➡️ `Center_Digit` / `Top_3_Head`
  - `Đánh/Trúng` ➡️ `Allocate/Hit` / `Win`

### 🔴 TASK 4: Nâng cấp AI System Prompt (Global Rule)
- **Mô tả:** Đưa **RULE 6: TAXONOMY SHIELD** vào file Global Context của dự án để ép buộc mạng nơ-ron của AI từ chối sinh ra các từ khóa nhạy cảm ngay trước khi Output được tạo ra.

---

## 4. Phân Tích Bán Kính Sát Thương (Blast Radius Analysis) & Kết Quả Deep Scan
Sau khi chạy công cụ `grep_search` với Regex `(?i)\b(lô|đề|càng|xiên|bóng|bệt|rơi|trúng|phế)\b` trên toàn bộ thư mục `src/`, hệ thống phát hiện **Hơn 250+ vi phạm** trải dài qua 15+ file cốt lõi. Dưới đây là phân loại mức độ rủi ro nếu thay đổi:

| Hạng mục / File bị ảnh hưởng | Loại Vi Phạm | Mức độ rủi ro (Break) | Chiến lược xử lý an toàn (Mitigation) |
| :--- | :--- | :---: | :--- |
| **Comments & Print Logs** <br>(VD: `simple_isolated_backtest.py`, `portfolio_optimizer.py`) | Chuỗi tĩnh (Strings, logs) | 🟢 **Thấp** | Thay thế toàn cầu (Search & Replace) an toàn. KHÔNG ảnh hưởng runtime. |
| **Test Assertions** <br>(VD: `assert "Lô Gan" in res.reason` trong `test_dinhso_risk_gate.py`) | Hardcode Strings trong Logic | 🟡 **Trung Bình** | Sửa Test Cases đồng thời với Logic Code (trong `risk_gate.py`). Nếu sửa lệch, test sẽ fail ngay lập tức. |
| **Dictionary Keys** <br>(VD: `results["Match2 (Lô)"]` trong `report_top10_experts.py`) | Logic truy xuất dữ liệu | 🔴 **Cao** | Sửa đồng bộ toàn bộ phạm vi file. Bắt buộc chạy lại script sau khi đổi key để tránh `KeyError`. |
| **File Names & Import Paths** <br>(VD: `trainer_xien.py`, `trainer_3_cang.py`) | Cấu trúc hệ thống (System Map) | 🔴 **Cực Cao** | **Đổi tên file vật lý:** `trainer_xien.py` ➡️ `trainer_combo.py`.<br>**Cập nhật `dinhso_engine.py`:** Sửa lại `TRAINER_SCRIPT_MAP` để ánh xạ đúng vào file mới. |
| **Database/ML Config Keys** <br>(VD: `lo_cost` trong `evolutionary_gym.py`) | Storage & Config | 🔴 **Cực Cao** | Áp dụng Backward Compatibility: Tạo biến mới `match2_cost`, nhưng map giá trị từ biến cũ nếu biến mới chưa có. Không xóa ngay lập tức ở Sprint này. |

---

## 5. Tiêu chí Hoàn Thành (Definition of Done)
1. Lệnh `python tools/taxonomy_guard.py` chạy thành công và báo `[PASS] 0 violations`.
2. Bất kỳ kỹ sư/AI nào cố tình thêm câu comment tiếng Việt vi phạm vào mã nguồn đều khiến `dinhso_engine.py` báo lỗi và từ chối khởi động.
3. Dự án thoát khỏi tình trạng rủi ro pháp lý về ngôn từ trong backend.
