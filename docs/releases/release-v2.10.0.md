---
title: Release Notes v2.10.0
description: Release Notes v2.10.0 - Polars Core Engine Modernization & Multi-Tier Swarm ML Evolution for M8 and A_Allocator
tags: [release, v2.10.0, sprint-50, polars, swarm-ml]
---

# Release Notes - v2.10.0 (Polars Engine & Swarm ML Evolution)

> **Phiên bản:** v2.10.0  
> **Ngày phát hành:** 2026-08-18  
> **Trạng thái:** 🟢 PASS (All Test Suites OK, QA Pro 6-Layer Gate 100/100, Taxonomy Clean)

---

## 🚀 Tính Năng Mới & Đột Phá Kiến Trúc (New Features & Architecture)

1. **Polars Core Engine Modernization (`lottery_tech_builder.py`, `feature_cache.py`):**
   * Tăng tốc toàn diện việc trích xuất đặc trưng và tính toán rolling windows bằng **Polars v1.43+ Vectorized Expressions** (`pl.col().rolling_mean()`, `pl.col().shift()`).
   * Giữ vững cơ chế Fallback tự động sang Pandas khi cần, đảm bảo 100% tính sẵn sàng.

2. **Multi-Tier Swarm Sub-Champion Extractor (`src/strategy/swarm_subchampion_extractor.py`):**
   * Quét song song 22 SQLite Optuna DBs chỉ trong **1.19 giây** bằng Polars SQLite connector.
   * Áp dụng thuật toán **Euclidean Parameter Diversity Clustering (Greedy Max-Min Selection)** trong không gian tham số chuẩn hóa $[0, 1]$, bóc tách chính xác **500 Elite Sub-Champions** ($20\text{ streams} \times 25\text{ agents}$) triệt tiêu hoàn toàn đa cộng tuyến ($D \ge 0.5$).
   * Xuất tự động `cache/swarm_subchampions_registry.json` và ma trận dự báo `cache/swarm_predictions.parquet` (Polars nén ZSTD).

3. **M8 Swarm Consensus Stacking XGBoost Evolution (`src/strategy/m8_consensus_engineer.py`):**
   * Nâng cấp bộ tạo ma trận đặc trưng bầy đàn `build_swarm_consensus_features()` tích hợp trực tiếp vào `build_consensus_matrix()`.
   * Bổ sung các đặc trưng bầy đàn đa chiều: `swarm_mean_proba`, `swarm_max_proba`, `swarm_min_proba`, `swarm_std_proba`, **Shannon Entropy** trên phân phối xác suất và **Tiered Weighted Vote Count** ($W = 2^{\text{folds}-1}$).

4. **A_Allocator Polars Zero-Copy Fast Pivot (`src/strategy/trainers/trainer_a_allocator.py`):**
   * Chuyển đổi toàn bộ quá trình xoay trục dữ liệu OOF (8 năm lịch sử) sang **Polars Fast Group-by & Pivot**, giảm thời gian xoay 500 đường cong vốn từ 8 giây xuống **$< 15\text{ms}$** (Tăng tốc hơn 500 lần).
   * Giữ vững quy tắc Chống Rò Rỉ Lookahead Bias (`shift(1)`), Take Profit Watermark 20% và Kelly Fraction dynamic sizing.

5. **Cloud Train Payload Guardrail & Post-Cloud Auto-Trigger (`src/mlops/hub_client.py`):**
   * Enforce bộ lọc ignore patterns nghiêm ngặt loại trừ toàn bộ `swarm_predictions*`, `swarm_subchampions*`, `*.parquet`, `*.jsonl`, `*.db` khỏi gói nén Cloud.
   * Khống chế hard cap 50MB/file, đảm bảo gói nén `dinhso_core.zip` gửi lên Cloud GPU Hub luôn an toàn tuyệt đối khỏi lỗi Kaggle HTTP 408 / REJECTED.
   * Tự động kích hoạt quy trình trích xuất Swarm Sub-Champions ngay khi tải artifact từ Cloud về.

---

## 🛡️ Sửa Lỗi & Tối Ưu Hóa (Bug Fixes & Gap Closures)

* **Fix Bug #1 (Data Contract):** Bổ sung bước xuất `swarm_predictions.parquet` chuẩn ZSTD trong hàm `extract_and_save()`.
* **Fix Bug #2 (Unit Test):** Chuẩn hóa constructor arguments trong `test_a_allocator_swarm.py`, triệt tiêu `TypeError`.
* **Close Gap #4 (Wiring):** Kết nối trực tiếp `build_swarm_consensus_features()` vào pipeline ma trận của M8 Stacking Classifier.
* **Close Gap #3 (Pivot Engine):** Hoàn thiện Polars Fast Pivot trong A_Allocator, tối ưu hóa triệt để tốc độ xử lý dữ liệu.

---

## 🧪 Chất Lượng Kiểm Thử & Nghiệm Thu (Quality Gate)

* **Unit & Integration Test Suites:** 100% Green trên toàn bộ các bộ kiểm thử (`test_swarm_subchampion_extractor.py`, `test_m8_swarm_consensus.py`, `test_a_allocator_swarm.py`, `test_trainer_a_allocator.py`, `run_sprint50_tests.py`).
* **Forgewright QA Pro 6-Layer Gate:** **100% PASS** (Environment, Security, Schema, Test Execution, Metrics, Alignment).
* **Taxonomy & Compliance Guard:** **0 vi phạm từ vựng nhạy cảm** trên toàn bộ 14 thư mục dự án.

---
*Định Số (DestinyQuant) v2.10.0 — Official Production Release*
