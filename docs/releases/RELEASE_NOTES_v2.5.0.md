# Dinh Số - MLOps V2.5 Release Notes (WFO Architecture)
**Date**: 2026-06-30
**Version**: v2.5.0

## 🚀 Tính Năng Mới & Nâng Cấp Kiến Trúc
- **WFOSplitter Core:** Chuyển đổi toàn bộ cơ chế Cross-Validation ngẫu nhiên sang **Walk-Forward Optimization (WFO)**.
- **Zero-Leakage Guarantee:** Khóa cứng khoảng cách Holdout Gap = 16 ngày để triệt tiêu vĩnh viễn Target Leakage.
- **Dumb Reporter (Leaderboard V2):** Cải tổ hoàn toàn `report_mlops_v2_top10.py` thành hệ thống Audit "mù" chỉ đọc file `_oos_audit.jsonl` (OOS Log), cắt đứt sự phụ thuộc vào inference trên RAM.
- **Unified Quant Export:** Cung cấp Tool xuất Parquet phân mảnh (`export_quant_pack.py`) sẵn sàng cho hệ thống Data Lake nội bộ.
- **Frontend Upgrade:** Thêm hiển thị Badge "WFO Certified", "Kiếp OOS", và "Sharpe Ratio" trên màn hình Leaderboard (`Leaderboard.jsx`).

## 🐞 Bug Fixes
- **L1/L2 Regularization Loss:** Fix lỗi mất cấu hình chống Overfitting (reg_alpha, reg_lambda, max_depth) khi Optuna merge tham số (Task 2).
- **Max Drawdown Âm Liên Tục:** Sửa triệt để BUG-7 trong tính toán Max Drawdown thông qua `np.maximum.accumulate` vectorization.
- **Combo PnL Survival:** Tái cấu trúc (override) vòng lặp vô hạn của Meta-Learner (M4 & Combo) để bảo toàn hàm sinh lãi `evaluate_combo_pnl` thay vì kế thừa Base vô tri.

## 🔒 Bảo Mật & Toàn Vẹn Dữ Liệu
- Hệ thống Trainer (M1-M3, M8, Combo) được chứng nhận **100% Passed 5-Layer Quality Gate**.
- Ngăn chặn hoàn toàn Overfitting nhờ hệ thống Audit 5 mảnh (`_save_champion_with_audit`): Weights, Thresholds, Audit Log, Memory Checkpoint, Version Metadata.
