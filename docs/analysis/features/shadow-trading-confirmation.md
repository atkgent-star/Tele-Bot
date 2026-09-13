# 🔍 BÁO CÁO PHÂN TÍCH & QUYẾT ĐỊNH KIẾN TRÚC: SHADOW TRADING CHO STAGING CANDIDATES

> **Mã tài liệu:** DECISION-HN1-SHADOW-TRADING  
> **Phiên bản:** v1.0 (Sprint 55 — Task 55.0d / Phát hiện HN1)  
> **Trạng thái:** APPROVED BY COUNCIL  
> **Tác giả:** Senior MLOps Engineer & Hội Đồng Kỹ Thuật ABI  
> **Câu hỏi cốt lõi:** Hệ thống có module "Sandbox Shadow Trading" chạy song song candidate staging với Champion thực không? Dữ liệu `table_model_signals` có sẵn cho pre-promote candidate không?

---

## 1. KẾT QUẢ RÀ SOÁT THỰC TẾ TRÊN DATABASE & MÃ NGUỒN

Hội đồng kỹ thuật đã tiến hành rà soát chuyên sâu toàn bộ cơ sở dữ liệu `dinhso.db` và các module inference hiện hành:

1. **Truy vấn bảng `table_model_signals` trong `dinhso.db`:**
   ```sql
   SELECT DISTINCT model_name FROM table_model_signals;
   ```
   - **Kết quả:** Danh sách mô hình chỉ gồm các luồng (streams) hoặc Champion đã được thăng hạng chính thức:
     `['a_allocator', 'm1_combo2', 'm1_match2', 'm1_match3', 'm1_top2', 'm1_top3', 'm2_combo2', 'm2_match2', 'm2_match3', 'm2_top2', 'm2_top3', 'm3_combo2', 'm3_match2', 'm3_match3', 'm3_top2', 'xgb_vip_ensemble', 'xgb_lo2']`.
   - **Không có bất kỳ bản ghi nào** của các candidate đang chờ thẩm định trong `models_staging/` (ví dụ: `MB_m3_match2_win_51_0225_m3_match2`).

2. **Rà soát Background Schedulers & Daemons:**
   - [`src/scripts/ml_inference_runner.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py) chỉ nạp và sinh tín hiệu cho các mô hình nằm trong `models_champion/` đã được active.
   - Không tồn tại module nào chạy "Shadow Paper Trading" ngầm cho các file trong `models_staging/`.

---

## 2. KẾT LUẬN & ĐÁNH GIÁ ẢNH HƯỞNG ĐẾN TASK 55.10a (F-A)

- **Kết luận:** **KHÔNG TỒN TẠI** Shadow Trading cho Candidate ở Staging trước khi được Promote.
- **Ý nghĩa đối với Task 55.10a (Forensic Gap F-A):**
  - Giả định ban đầu của F-A cho rằng *"mọi candidate pre-promote đều có thể đọc PnL từ `dinhso.db`"* là **không khả thi trên thực tế** đối với các candidate vừa được harvest từ Optuna.
  - Nếu cưỡng ép truy vấn `table_model_signals` cho candidate mới ở Chặng 4, hàm `replay_audit_from_db()` sẽ luôn nhận tập rỗng (0 rows) và gây gián đoạn chu trình tự động.

---

## 3. PHÂN ĐỊNH 2 CHẾ ĐỘ REPLAY TRONG HỆ THỐNG (CHUẨN HÓA THUẬT NGỮ)

Để đảm bảo tính nhất quán và triệt tiêu mâu thuẫn, Hội đồng thống nhất phân định rạch ròi 2 chế độ:

| Chế độ | Đối tượng áp dụng | Nguồn dữ liệu | Bản chất nghiệp vụ |
|---|---|---|---|
| **1. Sandbox Backtest Replay** | **Candidate mới tại Staging** (Pre-Promote — Chặng 3 & Chặng 4) | File weights `.json`/`.joblib` + 90 ngày kết quả `daily_draws` trong `dinhso.db` | Kiểm định thực chiến trên dữ liệu quá khứ độc lập (Deterministic 100%) |
| **2. Live DB Signal Replay** | **Champion đã Promote** (Post-Promote / Daily Auditor / Re-audit) | Tín hiệu phát sinh thực tế trong bảng `table_model_signals` kết hợp kết quả `daily_draws` | Đối soát PnL thực tế mà Champion đã phát lệnh ra thị trường |

---

## 4. QUYẾT ĐỊNH THIẾT KẾ CHO `src/mlops/signal_replay.py` (TASK 55.0e)

1. Hàm [`get_daily_pnl_series(model_name, days)`](file:///e:/GrowMindset/Dinh%20so/src/mlops/signal_replay.py) sẽ truy vấn `table_model_signals` kết hợp `daily_draws`.
2. Nếu truy vấn trả về rỗng (đối với staging candidate chưa chạy live), hàm sẽ trả về `[]` sạch sẽ, không crash, cho phép module gọi chuyển đổi thông minh sang `Sandbox Backtest Replay`.
3. Khi đối soát Champion thật (có signals), bắt buộc lọc `daily_draws.all_prizes IS NOT NULL` (MN3) để loại trừ các ngày chưa công bố kết quả.
