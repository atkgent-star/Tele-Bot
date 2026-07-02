---
title: Epic 4 — CMA-ES Evolutionary Gym
version: v2.0 (Đã sửa lỗi Kiến trúc sau Council Review)
date: 2026-07-02
status: APPROVED — Sẵn sàng Implement
author: ABI Council Review
refs:
  - docs/analysis/features/v5-pb-master.md (Epic 4, dòng 151-156)
  - src/strategy/module1_allocator.py (kelly_fraction = 0.25)
  - src/optimizer/optuna_tuner.py (gan_threshold, history_days)
  - src/data/stake_audit_log.py (Audit trail)
---

# PRD: Epic 4 — CMA-ES Evolutionary Gym (v2.0)

## 1. Feature Overview (English — For AI Agent)

**Feature Name**: CMA-ES Parameter Evolutionary Gym  
**Goal**: Replace all hardcoded risk-management thresholds currently scattered across
`module1_allocator.py`, `statistical_strategy.py`, `runner.py` and others with a
single, versioned `GlobalGene` contract.  A CMA-ES optimization loop runs a Nested
Walk-Forward test to discover the gene that maximises OOS PnL **without touching the
ML Feature Pipeline at runtime**.  
**Target Users**: Quant Researchers, System Administrators

### User Stories (English)
- As a Quant Researcher, I want all risk parameters gathered in one `GlobalGene`
  Pydantic model so I can change an assumption in one place.
- As a System Administrator, I want the CMA-ES loop to run overnight and promote the
  Champion Gene automatically so that production never uses a stale hardcode again.

---

## 2. Mô Tả Tính Năng (Vietnamese — For Developers)

**Tên tính năng**: Tiến hóa tham số rủi ro toàn cục (CMA-ES Evolutionary Gym)

**Mục tiêu**: Loại bỏ các con số cứng (`kelly_fraction = 0.25`, `gan_threshold = 25`,
`max_stream_cap = 0.08` ...) đang rải rác ở nhiều file. Gom về một `GlobalGene` và cho
CMA-ES tự tìm bộ tham số sinh lời cao nhất trên tập dữ liệu Out-of-Sample.

**Phân biệt quan trọng (Council Fix)**:

| Nhóm tham số | Đặc điểm | Xử lý |
|---|---|---|
| **Tier-A: Capital Allocation** | `kelly_fraction`, `max_stream_cap`, `cutloss_threshold` | ✅ CMA-ES đổi live — rất nhẹ |
| **Tier-B: Statistical Signal Weights** | `gan_threshold`, `hot_window`, `w_freq`, `w_hot`, `w_gan`, `w_pairs`, `w_headtail`, `w_streak` | ✅ CMA-ES đổi live — nhẹ |
| **Tier-C: Feature Lookback (ĐÓNG BĂNG)** | `lookback_window_30`, `lookback_window_7` | ❌ CMA-ES **KHÔNG** đổi runtime — Phải Pre-compute |

**Lý do đóng băng Tier-C**: Mỗi lần thay đổi lookback đòi hỏi rebuild toàn bộ Feature
Matrix từ DB (SQL + Pandas rolling). CMA-ES chạy ~5,000 eval × rebuild = **nhiều ngày**.
Giải pháp: Pre-compute sẵn cột `feat_7d`, `feat_14d`, `feat_30d` vào DB trước khi chạy
Gym. CMA-ES chỉ làm **Feature Selection** (chọn cột nào dùng) thay vì build cột mới.

---

## 3. Technical Requirements (English — For AI)

### Gene Schema (Source of Truth)
```
GlobalGene {
  # Tier-A: Capital Allocation
  kelly_fraction:   float  [0.05, 0.40]   # Replaces Module1Allocator default 0.25
  max_stream_cap:   float  [0.03, 0.12]   # Replaces hardcoded 0.08 / 0.05 in allocator
  cutloss_threshold: float [-0.50, 0.0]   # Anti-Sniper drawdown cut

  # Tier-B: Statistical Signal (replaces optuna_tuner.py params)
  gan_threshold:    int    [10, 35]        # Replaces runner.py hardcode 25
  hot_window:       int    [3, 14]
  w_freq:           float  [0.05, 0.50]
  w_hot:            float  [0.05, 0.40]
  w_gan:            float  [0.0, 0.30]
  w_pairs:          float  [0.0, 0.30]
  w_headtail:       float  [0.0, 0.20]
  w_streak:         float  [0.0, 0.30]
  weight_stat:      float  [0.5, 1.0]     # Stat vs Astro blend

  # Tier-C: Feature Lookback (FROZEN — Feature Selection only)
  use_feat_7d:      bool   # True/False
  use_feat_30d:     bool   # True/False
}
```

### Nested WFO Protocol
- **Train fold**: 2020-01-01 → 2023-12-31 (Backtest fitness)
- **Validation fold**: 2024-01-01 → 2024-12-31 (Choose Champion)
- **Holdout fold**: 2025-01-01 → 2025-12-31 (Final OOS test — 1 shot only)
- **Fitness function**: `Validation_PnL − 2.0 × Max_Drawdown_Penalty`
- **Promotion rule**: Champion Gene promoted only if Holdout PnL > 0 AND
  Holdout_PnL / Validation_PnL ∈ [0.6, 1.5] (anti-overfit guard)

### Functional Requirements
**REQ-F-001**: Create `src/strategy/gene_schema.py` — strict Pydantic v2 model with
Field validators for all bounds.  
**REQ-F-002**: Refactor `Module1Allocator.__init__` to accept optional `gene: GlobalGene`
parameter. If present, override `kelly_fraction` and `max_stream_cap`.  
**REQ-F-003**: Refactor `runner.py` and `historical_5y_runner.py` to load `champion_gene.json`
at startup and pass `gan_threshold`, signal weights to `StatisticalStrategy.analyze()`.  
**REQ-F-004**: Create `src/scripts/epic4_cmaes_optimizer.py` — the main Gym runner.  
**REQ-F-005**: Save Champion Gene to `cache/champion_gene.json`; log each generation's
best fitness to `cache/cmaes_history.jsonl`.  
**REQ-F-006**: Pre-compute lookback feature columns into DB or Parquet cache BEFORE
running the Gym (offline step, NOT inside the CMA-ES loop).

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese)

### Luồng thực thi chính

```
[OFFLINE - Chạy 1 lần] Pre-compute lookback cache (feat_7d, feat_14d, feat_30d)
        ↓
[epic4_cmaes_optimizer.py]
  → Khởi tạo quần thể CMA-ES (sigma0 = 0.3)
  → Với mỗi thế hệ (50-100 gen):
      • Parallel-evaluate N cá thể (multiprocessing)
      • Mỗi cá thể: Chạy VirtualTrading(gene) trên Train+Validation fold
      • Ghi fitness → cache/cmaes_history.jsonl
  → Chọn Champion theo Validation PnL
  → Final OOS test trên Holdout (1 lần, không được loop)
  → Nếu pass promotion rule → ghi cache/champion_gene.json
        ↓
[Hệ thống production]
  → Load champion_gene.json khi khởi động
  → Dùng gene.kelly_fraction, gene.gan_threshold thay vì hardcode
```

### Quy tắc nghiệp vụ

- **BR-1**: Nếu `champion_gene.json` không tồn tại, hệ thống dùng default gene (hardcode cũ)
  — không được crash.
- **BR-2**: Mỗi lần Gym chạy xong phải ghi phiên bản vào `cache/champion_gene.json` dưới
  dạng `{"version": "v1", "generated_at": "...", "gene": {...}, "validation_pnl": ...,
  "holdout_pnl": ...}`.
- **BR-3**: Không được xóa `cmaes_history.jsonl` — chỉ append. Phục vụ audit trail.

---

## 5. Success Metrics

| KPI | Target |
|---|---|
| Holdout PnL | > 0 (dương) |
| Holdout / Validation PnL ratio | ∈ [0.6, 1.5] |
| Gym runtime (100 gen × 20 pop) | < 2 giờ |
| Zero hardcoded thresholds remaining | `grep -r "= 0.25" src/strategy/module1_allocator.py` → rỗng |

---

## 6. Feature Breakdown — Bite-Sized Tasks

### US-001: Gene Schema Contract (V5-4.1)
- **Acceptance Criteria**:
  - [x] AC1: `src/strategy/gene_schema.py` tồn tại với Pydantic v2 `Field(ge=, le=)` validators.
  - [x] AC2: Test command: `python -c "from src.strategy.gene_schema import GlobalGene; g = GlobalGene(); print(g)"` không lỗi.
  - [x] AC3: Có `GlobalGene.default()` classmethod trả về gene mặc định (= giá trị hardcode cũ).

### US-002: Refactor Module1Allocator (V5-4.2)
- **Acceptance Criteria**:
  - [x] AC1: `Module1Allocator.__init__` chấp nhận `gene: Optional[GlobalGene] = None`.
  - [x] AC2: Nếu gene có mặt, dùng `gene.kelly_fraction` và `gene.max_stream_cap`.
  - [x] AC3: Nếu không có gene, dùng default cũ (backward-compatible).

### US-003: Refactor Runner Với Gene (V5-4.3)
- **Acceptance Criteria**:
  - [x] AC1: `runner.py` load `cache/champion_gene.json` nếu tồn tại, else dùng `GlobalGene.default()`.
  - [x] AC2: Truyền `gene.gan_threshold`, signal weights vào `StatisticalStrategy.analyze()`.

### US-004: CMA-ES Gym Runner (V5-4.4)
- **Acceptance Criteria**:
  - [x] AC1: `src/scripts/epic4_cmaes_optimizer.py --dry-run` chạy 2 generations và in kết quả mà không crash.
  - [x] AC2: Sử dụng `multiprocessing` (spawn) để parallel-evaluate — không OOM.
  - [x] AC3: Sau mỗi generation, append dòng JSON vào `cache/cmaes_history.jsonl`.

### US-005: Champion Gene Promotion (V5-4.5)
- **Acceptance Criteria**:
  - [x] AC1: Sau khi Gym chạy xong, `cache/champion_gene.json` được tạo với schema đủ fields.
  - [x] AC2: Nếu holdout PnL ≤ 0, script báo WARN và GIỮ NGUYÊN gene cũ (không overwrite).
