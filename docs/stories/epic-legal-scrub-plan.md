# Epic: Tự động hóa Legal Scrub & Bức tường lửa Taxonomy (Taxonomy Guard)
*Ngày tạo: 2026-06-27*
*Mục tiêu: Loại bỏ vĩnh viễn và tự động ngăn chặn việc sử dụng từ ngữ nhạy cảm (L*, Đ*, C*ng, X**n...) trong toàn bộ vòng đời phát triển của dự án Dinh So.*

---

## 1. Bối Cảnh (Context)
Các đợt "Legal Scrub" (Làm sạch pháp lý) trước đây (Task 1.8 và Sprint 32) chỉ giải quyết bề nổi (đổi tên trên Frontend UI, đổi log Telegram). Tuy nhiên, tầng Deep Backend (Core ML, `feature_engineer.py`, các file trainer mới) vẫn chứa đầy rẫy các thuật ngữ nhạy cảm trong comment, biến số và print terminal. Điều này gây ra hiện tượng **"Contextual Priming"** — làm ô nhiễm bộ nhớ của AI khi đọc code, khiến AI liên tục vi phạm quy tắc an toàn.

## 2. Giải Pháp Kiến Trúc (Solution Architecture)
Chuyển đổi từ "Dọn dẹp thủ công" sang **"Kiểm duyệt bằng máy (Linting Gate)"**. Bất cứ đoạn code nào vi phạm Taxonomy SOP sẽ làm sập pipeline (Fail-Fast), buộc AI/Engineer phải sửa ngay lập tức trước khi chạy hệ thống.

---

## 3. Các Tác Vụ Cốt Lõi & Trình Tự Thực Thi An Toàn
*(Dựa trên Ma trận Thực thi được Hội đồng Phân tích chuẩn hóa để tránh lỗi Tự Block)*

### Bước 1: 🔴 TASK 1: Xây dựng công cụ Taxonomy Guard
- **File:** `tools/taxonomy_guard.py`
- **Tính năng:** Linter chứa Blacklist Regex `\b(Combo|Top|Center_Digit|xiên|bóng|bệt|rơi|Hit|phế|lo|de|cang|xien|danh|trung)\b`. Quét `src/` và `docs/`. Phát hiện vi phạm sẽ in ra lỗi và ném Exit Code 1. (Đây là thước đo độ sạch của hệ thống).

### Bước 2: 🔴 TASK 3: Thực thi Deep Scrub theo chuẩn Blast Radius
*Phải dọn dẹp sạch sẽ 250+ vi phạm hiện có TRƯỚC KHI bật Guard.*
- **Task 3.1 (Rủi ro Cực Cao):** Đổi tên file vật lý (`trainer_xien.py` ➡️ `trainer_combo.py`, `trainer_l3_cang.py` ➡️ `trainer_center_digit.py`). Sửa `TRAINER_SCRIPT_MAP` trong `src/dinhso_engine.py`.
- **Task 3.2 (Rủi ro Cực Cao):** Áp dụng Backward Compatibility cho cấu hình: `match2_cost = config.get("match2_cost", config.get("lo_cost", 23000))`. Tương tự cho `top2_cost`, `combo_cost`.
- **Task 3.3 (Rủi ro Cao):** Sửa đồng bộ Dictionary Keys & Test Assertions (VD: `"Match2 (Combo)"` ➡️ `"Match 2 (Intraday)"`, `"Combo Gan"` ➡️ `"Dormant Match"` trong `risk_gate.py` và `test_dinhso_risk_gate.py`).
- **Task 3.4 (Rủi ro Thấp):** Càn quét thay thế toàn bộ tàn dư tiếng Việt trong Print Logs và Comments bằng thuật ngữ chuẩn tiếng Anh.

### Bước 3: 🔴 TASK 2: Tích hợp Lưới lọc (Guardrails) vào MLOps Engine
- **File:** `src/dinhso_engine.py` và `src/scripts/ml_inference_runner.py`
- **Mô tả:** Sau khi codebase ĐÃ SẠCH ở Bước 2, ta mới gắn đoạn script kiểm tra `taxonomy_guard.py` vào đầu Engine. Từ nay về sau, nếu code có từ bẩn, chương trình lập tức `sys.exit`.

### Bước 4: 🔴 TASK 4: Nâng cấp AI System Prompt (Global Rule)
- **Mô tả:** Đưa **RULE 6: TAXONOMY SHIELD** vào file Global Context (`.agent/workflows/abi.md` hoặc .brain). 
  - Quy định bắt buộc: Combo ➡️ match2, Top ➡️ top2, Center_Digit ➡️ center_digit, xiên 2 ➡️ combo2, Hit ➡️ hit, Combo gan ➡️ dormant_match.

---

## 4. Phân Tích Bán Kính Sát Thương (Blast Radius Analysis) & Kết Quả Deep Scan
Sau khi chạy công cụ `grep_search` với Regex `(?i)\b(Combo|Top|Center_Digit|xiên|bóng|bệt|rơi|Hit|phế)\b` trên toàn bộ thư mục `src/`, hệ thống phát hiện **Hơn 250+ vi phạm** trải dài qua 15+ file cốt lõi. Dưới đây là phân loại mức độ rủi ro nếu thay đổi:

| Hạng mục / File bị ảnh hưởng | Loại Vi Phạm | Mức độ rủi ro (Break) | Chiến lược xử lý an toàn (Mitigation) |
| :--- | :--- | :---: | :--- |
| **Comments & Print Logs** <br>(VD: `simple_isolated_backtest.py`, `portfolio_optimizer.py`) | Chuỗi tĩnh (Strings, logs) | 🟢 **Thấp** | Thay thế toàn cầu (Search & Replace) an toàn. KHÔNG ảnh hưởng runtime. |
| **Test Assertions** <br>(VD: `assert "Combo Gan" in res.reason` trong `test_dinhso_risk_gate.py`) | Hardcode Strings trong Logic | 🟡 **Trung Bình** | Sửa Test Cases đồng thời với Logic Code (trong `risk_gate.py`). Nếu sửa lệch, test sẽ fail ngay lập tức. |
| **Dictionary Keys** <br>(VD: `results["Match2 (Combo)"]` trong `report_top10_experts.py`) | Logic truy xuất dữ liệu | 🔴 **Cao** | Sửa đồng bộ toàn bộ phạm vi file. Bắt buộc chạy lại script sau khi đổi key để tránh `KeyError`. |
| **File Names & Import Paths** <br>(VD: `trainer_xien.py`, `trainer_3_cang.py`) | Cấu trúc hệ thống (System Map) | 🔴 **Cực Cao** | **Đổi tên file vật lý:** `trainer_xien.py` ➡️ `trainer_combo.py`.<br>**Cập nhật `dinhso_engine.py`:** Sửa lại `TRAINER_SCRIPT_MAP` để ánh xạ đúng vào file mới. |
| **Database/ML Config Keys** <br>(VD: `lo_cost` trong `evolutionary_gym.py`) | Storage & Config | 🔴 **Cực Cao** | Áp dụng Backward Compatibility: Tạo biến mới `match2_cost`, nhưng map giá trị từ biến cũ nếu biến mới chưa có. Không xóa ngay lập tức ở Sprint này. |

---

## 5. Tiêu chí Hoàn Thành (Definition of Done)
1. Lệnh `python tools/taxonomy_guard.py` chạy thành công và báo `[PASS] 0 violations`.
2. Bất kỳ kỹ sư/AI nào cố tình thêm câu comment tiếng Việt vi phạm vào mã nguồn đều khiến `dinhso_engine.py` báo lỗi và từ chối khởi động.
3. Dự án thoát khỏi tình trạng rủi ro pháp lý về ngôn từ trong backend.
