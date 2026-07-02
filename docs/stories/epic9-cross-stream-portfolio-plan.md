---
title: Epic 9 — Cross-Stream Portfolio Optimizer
version: v1.0
date: 2026-07-03
status: APPROVED
author: ABI Council
---

# PRD: Epic 9 — Cross-Stream Portfolio Optimizer

## 1. Feature Overview
**Feature Name**: Cross-Stream Portfolio Optimizer
**Goal**: Combine signals from multiple streams (`match2`, `top2`, `m3`, etc.) intelligently instead of independently.
- Avoid over-exposure when highly correlated streams agree on the same number.
- Amplify conviction when uncorrelated streams independently agree on the same number.
- Allocate capital using Multi-Asset Kelly criterion based on stream covariance.

## 2. Mô Tả Tính Năng (Vietnamese)
**Tên tính năng**: Trình tối ưu hóa danh mục Đa-luồng

Khi hệ thống có nhiều luồng cùng dự báo (VD: Cùng dự báo số 45 sẽ ra giải đặc biệt):
- Nếu 2 luồng có tương quan (correlation) cao > 0.5: Chúng không mang lại thông tin mới. Không tăng vốn mạnh.
- Nếu 2 luồng hoàn toàn độc lập (correlation thấp): Bằng chứng cực mạnh, sẽ kích hoạt **Signal Amplifier**.

Công thức khuếch đại:
`amplify_factor = 1 + (n_agree - 1) * (1 - avg_correlation)`

Đồng thời, áp dụng **Multi-Asset Kelly** để tính toán phân bổ vốn giữa các stream thay vì chia đều.

## 3. Technical Requirements
**REQ-F-001**: Create `CrossStreamOptimizer` class in `src/strategy/cross_stream_optimizer.py`.
**REQ-F-002**: Method `compute_correlation_matrix(stream_pnl_histories)` to calculate Pearson correlation between streams.
**REQ-F-003**: Method `calculate_amplify_factor(n_agree, avg_correlation)` based on the PB formula.
**REQ-F-004**: Method `compute_multi_asset_kelly(covariance_matrix, mean_returns)` for optimal capital allocation.

## 4. Feature Breakdown — Bite-Sized Tasks

| Task ID | Description | Target File | Status |
|---|---|---|---|
| **V5-9.1** | Tạo class `CrossStreamOptimizer` với logic tính Correlation Matrix và Signal Amplifier. | `src/strategy/cross_stream_optimizer.py` | ✅ DONE |
| **V5-9.2** | Viết hàm `compute_multi_asset_kelly` bằng nghịch đảo ma trận Covariance. | `src/strategy/cross_stream_optimizer.py` | ✅ DONE |
| **V5-9.3** | Viết Test kiểm chứng Amplifier và Kelly. | `tests/test_cross_stream_optimizer.py` | ✅ DONE |
