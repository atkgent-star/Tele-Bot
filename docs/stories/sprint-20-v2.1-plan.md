---
title: Sprint 20 v2.1 (Claude Review Integration) - Kế Hoạch Triển Khai
description: Kế hoạch triển khai các bản vá lỗi và nâng cấp theo Top xuất từ bản Review v2.1 của Claude cho Sprint 20. Tập trung vào M4 Regime, M6 Cold Start, Diversity Score, và Regime-Aware Kelly.
status: PLANNING
---

# Kế Hoạch Triển Khai Kiến Trúc v2.1 (Tích Hợp Claude Review)

Tài liệu này vạch ra lộ trình thực thi các bản vá kiến trúc dựa trên bản Đánh giá Toàn diện v2.1 của Hội đồng Chuyên gia (Claude Review), nhằm hoàn thiện 100% hệ thống Đa Tác Vụ (Multi-Agent Swarm).

## ⚠️ Thông Báo Quan Trọng Chờ Xác Nhận (User Review Required)

- **Quyết định về Thứ tự Ưu tiên:** Hệ thống Top xuất tuân thủ triệt để lộ trình của Claude: Xử lý các lỗi **Blocking** (Gap 1 và Gap 3) ngay lập tức vì nó ảnh hưởng trực tiếp đến PnL. Các tính năng về Logging và Giao diện (Gap 4, Gap 5) sẽ làm sau cùng.
- **Về Gap 3 (Pre-warm M6):** Script này sẽ chạy lùi về 365 ngày lịch sử. Database `trading_memory.db` của bạn hiện tại đã cào đủ 1 năm dữ liệu chưa? Hay chúng ta cần chạy Data Backfill (như thảo luận ở các phiên trước) trước khi chạy Pre-warm M6?

---

## 🚀 Giai đoạn 1: Vá Lỗ Hổng Tử Huyệt (Blocking & Core Logic)

### 1.1. Gap 1: M4 Regime Multiplier (Blocking)
- **File cần sửa:** `src/strategy/vltk/meta_learner.py`
- **Mô tả:** Sửa lại hàm `predict` và `train` của Meta-Learner. Thay vì để M4 dự báo xong M5 mới can thiệp, hệ thống sẽ nhân `regime_multipliers` (Trending, Ranging, Chaos) vào thẳng OOF Probas của M1, M2, M3 **TRƯỚC KHI** đẩy vào M4. Thêm `regime_encoded` làm một feature độc lập để M4 tự học context.

### 1.2. Gap 3: M6 Cold Start Vulnerability (Quan trọng)
- **File cần tạo:** `src/scripts/prewarm_m6_calibrator.py`
- **Mô tả:** Tạo script mới để chạy giả lập 365 ngày lịch sử cho `KnowledgeBaseCalibrator`.
- **Output kỳ vọng:** File cache `m6_prewarm_state.pkl` lưu sẵn bộ trọng số (Weights) của 64 Quẻ, giúp M2 (Vạn Lý) có thể bắt đầu Allocate thực tế ngay lập tức với độ chính xác cao nhất.

---

## 📈 Giai đoạn 2: Tối Ưu Phân Bổ Vốn & Thẩm Định Agent (High Priority)

### 2.1. Gap 2: Diversity Score (Chống giả tạo đa dạng)
- **File cần sửa:** `src/optimizer/model_leaderboard.py`
- **Mô tả:** Tích hợp công thức Jensen-Shannon Divergence (JSD) vào hàm tính PRUDEX-Compass. Nếu Agent dự báo giống hệt đám đông, điểm Diversity của nó sẽ bị ép về 0.

### 2.2. Cải tiến 2: Confidence Decay (Chống Zombie Elo)
- **File cần sửa:** `src/optimizer/model_leaderboard.py`
- **Mô tả:** Bổ sung logic trừ hao Elo (2% mỗi ngày) nếu Agent nằm im không giao dịch, ép Elo về mức cơ sở (500) nếu nghỉ quá lâu.

### 2.3. Cải tiến 3: Regime-Aware Kelly (Tối ưu lợi nhuận)
- **File cần sửa:** `src/strategy/auto_trainer.py` hoặc file quản lý Vốn.
- **Mô tả:** Gỡ bỏ mức Kelly cố định (1/4). Triển khai bảng phân bổ linh hoạt: Ranging + Legend = 40% vốn; Chaos + Probation = 8% vốn.

---

## 🧬 Giai đoạn 3: Theo Dõi Di Truyền & Log Kiểm Toán (Medium Priority)

### 3.1. Gap 5: Agent Lineage Tracking
- **File cần tạo:** `src/strategy/lineage_registry.py`
- **Mô tả:** Khởi tạo class `LineageRegistry` lưu dữ liệu JSON. Ghi nhận `parent_a_id` và `parent_b_id` khi lai ghép gen (Crossover) để vẽ cây Phả Hệ.

### 3.2. Gap 4: Stake Audit Log
- **File cần tạo:** `src/data/stake_audit_log.py`
- **Mô tả:** Lưu file `stake_audit.jsonl` dạng append-only. Lưu lại chữ ký của từng quyết định (Dùng % Kelly bao nhiêu, Regime đang là gì, M4 Confidence bao nhiêu).

---

## 📋 Tiêu Chí Nghiệm Thu (Verification Plan)

1. Chạy `pytest tests/strategy/test_meta_learner.py` đảm bảo M4 nhận đúng Input đã scale bởi Regime.
2. Chạy thử `python src/scripts/prewarm_m6_calibrator.py` kiểm tra phân rã trọng số của 64 Quẻ.
3. Review file `m6_prewarm_state.pkl` xem có Quẻ nào bị dính trọng số < 0.3 không (để xem xét loại bỏ).
