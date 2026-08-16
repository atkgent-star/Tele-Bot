## Refactoring Plan & Code Smells Analysis

Qua quá trình rà soát lại (Refactor), tôi phát hiện một số "lỗ hổng" (code smells) và các rủi ro có thể gây ra lỗi logic hoặc sập hệ thống (Crash/OOM) trong tương lai. Dưới đây là kế hoạch Refactor Top xuất:

### P0 - Critical (Phải sửa ngay để tránh lỗi Logic & Crash)

**1. Lỗi tham số `--loops` bị bỏ qua khi chọn "ALL"**
- **Vấn Top:** Khi bạn chọn "Tất cả các luồng" trên Frontend và set số vòng lặp là 50 (ví dụ), API sẽ gọi `train_all_streams.py`. Tuy nhiên, file này không hề nhận tham số `--loops` từ API, dẫn đến việc nó luôn ép các luồng con chạy với cấu hình mặc định (300 vòng).
- **Giải pháp:** Bổ sung `argparse` cho `train_all_streams.py` và truyền `--loops` từ `dinhso_engine.py` sang.

**2. Rủi ro tràn RAM (Memory Leak) ở các luồng phụ**
- **Vấn Top:** Ở file `trainer_de.py`, tôi thấy bạn đã xử lý cực kỳ tốt việc dọn rác RAM (`del study`, `gc.collect()`) sau mỗi vòng lặp Optuna. Tuy nhiên, các file như `trainer_combo2.py` có ghi chú `# TODO: Fix memory leak issue when looping Optuna`. Nếu thiếu `gc.collect()`, chạy 300 vòng Optuna liên tục sẽ gây tràn RAM (OOM) trên máy tính Mini.
- **Giải pháp:** Đồng bộ hóa cơ chế chống tràn RAM (Amnesia Random Restart) từ `trainer_de.py` sang tất cả các file Trainer còn lại.

### P1 - High Priority (Nên sửa để đồng bộ hệ thống)

**3. Khả năng "Stop" tiến trình từ Orchestrator**
- **Vấn Top:** Nút Stop trên Frontend hiện tại có thể giết chết các tiến trình được tạo ra từ API `/api/pipeline/train`. NHƯNG, nếu hệ thống đang tự động chạy ngầm theo lịch trình (Weekly Job) thông qua `orchestrator.py`, nó sử dụng `subprocess.run` (chặn đồng bộ) thay vì ném vào `RUNNING_PROCESSES`. Hậu quả là nút Stop sẽ **không có tác dụng** đối với luồng chạy tự động.
- **Giải pháp:** Sửa đổi `orchestrator.py` để sử dụng `subprocess.Popen` và gắn tiến trình vào danh sách `RUNNING_PROCESSES` của engine để nút Stop có thể giết chết được mọi thứ.

### P2 - Nice to Have (Tối ưu hóa tài nguyên)

**4. Chạy đồng thời vs Chạy tuần tự**
- **Vấn Top:** Khi chọn "ALL", `train_all_streams.py` sẽ bật 7 luồng chạy **ĐỒNG THỜI** (Concurrent). Trong khi đó, nếu bạn tự tay tick chọn 7 luồng trên Frontend, `trigger_train` sẽ chạy chúng **TUẦN TỰ** (Sequential). Việc chạy đồng thời 7 luồng XGBoost + Optuna trên một máy tính cục bộ rất dễ gây ngẽn cổ chai CPU 100%.
- **Giải pháp:** Cấu hình lại để `train_all_streams.py` kiểm tra dung lượng RAM/CPU trước khi bật luồng, hoặc thống nhất chỉ chạy Tuần tự (Sequential) để bảo vệ tuổi thọ phần cứng.
