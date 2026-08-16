# PRD Compliance Verification Report
**Date:** 2026-06-05
**Target:** `docs/stories/sprint-15-vltk-plan.md` (Sprint 15: VLTK Meta-Learner Integration)

## 📊 Verification Result: 75% Compliant (PARTIAL)

Quá trình rà soát Codebase đối chiếu với yêu cầu của Sprint 15 đã phát hiện một số sai lệch và thiếu sót so với PRD/Backlog.

### 🟢 Completed (Đã hoàn thành tốt)
- [x] **Task 1.1:** Tạo bảng `table_vltk_signals` trong `src/data/database.py` bằng SQLAlchemy. (Tồn tại ở line 154).
- [x] **Task 1.3:** Nâng cấp `feature_engineer.py` lưu toàn bộ 5 phân lớp (`_top_signal_5d = today_de_full`). (Tồn tại ở line 251).
- [x] **Task 3.2:** Bơm dữ liệu từ 5 Engine vào bảng `table_vltk_signals` bằng `bulk_save_objects` để tối ưu I/O.
- [x] **Task 3.3:** Cập nhật Ground Truth (Độ hội tụ thực tế `hit_count`) cho tín hiệu dự báo lịch sử.

### ❓ Deviation (Làm sai thiết kế ban đầu)
- **Task 2.1 - 2.5 (Các Engines: Numerology, Wuxing, Luoshu, Meihua, Iching):** 
  - Yêu cầu: Viết vào `src/astro/` để chạy Offline.
  - Thực tế: Đã viết code Native Python nhưng lại đặt trong thư mục `src/strategy/vltk/`. Mặc dù logic vẫn chạy đúng và đã import thành công vào `generate_vltk_history.py`, nhưng sai vị trí so với thiết kế kiến trúc.

### ⚠️ Partial (Hoàn thành một phần)
- **Task 3.1 (generate_vltk_history.py):**
  - Yêu cầu/Giải pháp Top xuất: Lặp 10 năm draw_result và dùng `concurrent.futures.ProcessPoolExecutor` để chống thắt cổ chai CPU.
  - Thực tế: File `generate_vltk_history.py` chỉ chạy vòng lặp tuần tự `for i, draw in enumerate(draws):`. Không hề thấy shadow dáng của xử lý đa luồng (Multiprocessing). Điều này có thể khiến việc generate 10 năm dữ liệu mất quá nhiều thời gian như đã cảnh báo trong phần Rủi Ro.

### 🔴 Missing (Chưa làm/Bỏ sót)
- [ ] **Task 1.2 (Garbage Collection TTL):**
  - Yêu cầu: Xóa dữ liệu dự báo quá 3 ngày (chỉ giữ lại dữ liệu đã gán nhãn).
  - Thực tế: Script `nightly_maintenance.py` CHỈ xóa các tệp nháp `.abi_cache/tmp/` cũ hơn 3 ngày, hoàn toàn KHÔNG CÓ đoạn code nào thực hiện xóa DB (TTL) cho `table_vltk_signals`. 

---

## 💡 Recommendation (Khuyến nghị từ Hội đồng ABI)
1. **P0 (Critical):** Bổ sung ngay logic dọn dẹp Database (TTL > 3 ngày cho tín hiệu chưa hit) vào `nightly_maintenance.py` để tránh phình to CSDL khi chạy Live.
2. **P1 (Performance):** Refactor lại `generate_vltk_history.py` áp dụng `ProcessPoolExecutor` như thiết kế, nếu vòng lặp tuần tự chạy quá chậm (tính toán hàng vạn quẻ).
3. **P2 (Architecture):** Thống nhất lại với Architect xem việc để các engine VLTK ở `src/strategy/vltk/` có hợp lệ không. Nếu hợp lệ, cần cập nhật lại `sprint-15-vltk-plan.md` để khớp với thực tế. Ngược lại, cần move file sang `src/astro/`.
