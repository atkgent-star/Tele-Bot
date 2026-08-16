---
title: "Sprint 14 Plan: Evolution Engine v2"
description: "Phân rã task chi tiết, dependencies, và estimate cho Sprint 14"
date: 2026-05-31
ref:
  - docs/planning/sprint-14-prd.md
  - docs/analysis/features/evolution-engine-feasibility.md
tags: [plan, sprint-14, tasks]
---

# Sprint 14 Plan: Evolution Engine v2

> **PRD**: [sprint-14-prd.md](../planning/sprint-14-prd.md)
> **Analysis**: [evolution-engine-feasibility.md](../analysis/features/evolution-engine-feasibility.md)
> **Brainstorm**: [evolution-engine-v2-2026-05-31.md](../brainstorm/evolution-engine-v2-2026-05-31.md)

---

## Tổng quan Sprint

| Thuộc tính | Giá trị |
|-----------|---------|
| **Sprint** | 14 |
| **Tên** | Evolution Engine v2 |
| **Thời gian dự kiến** | 4 pha (6-8 tuần) |
| **Chia thành** | Phase A → B → C → D (tuần tự) |
| **Tiền Top 2** | Sprint 13 (Feature Engineering) hoàn thành |

---

## Phase A: Model Report Card & Leaderboard (Tuần 1-2)

> **Mục tiêu**: Xây dựng hệ thống đánh giá và phân hạng model tự động
> **Ref**: FR-01 trong PRD

### Tasks

| Task | Mô tả | File target | Dependencies | Estimate |
|------|-------|------------|--------------|----------|
| **A.1** | Tạo `ModelEvaluator` — Quét models, tính metrics, gán rank 5-Tier | `src/optimizer/model_evaluator.py` | Không | [x] |
| **A.2** | Tạo `ModelLeaderboard` — Dashboard CLI + JSON export | `src/optimizer/model_leaderboard.py` | A.1 | [x] |
| **A.3** | Refactor output trainer → Sinh `*_report_card.json` chuẩn hóa | Sửa `holdout_validator.py` | A.1 | [x] |
| **A.4** | Tạo Model Archive — Lưu metadata nhẹ khi xóa binary (FR-04) | `src/optimizer/model_archiver.py` | A.1 | [x] |
| **A.5** | Cleanup `/models/` — Archive Eliminated, giữ Champion+Contender | Script cleanup | A.1 + A.4 | [x] |
| **A.6** | Tạo `config/evolution_settings.json` — Cấu hình tập trung (FR-05) | `config/evolution_settings.json` | A.1 | [x] |
| **A.7** | Test & validate — Chạy leaderboard trên 111 champions hiện có | — | A.1 + A.2 | [x] |

**Deliverables Phase A:**
- [x] `model_evaluator.py` chạy được, quét + rank tất cả models
- [x] `model_leaderboard.py` in bảng xếp hạng CLI
- [x] `model_archiver.py` lưu metadata khi xóa binary
- [x] `config/evolution_settings.json` với tiêu chí ranking configurable
- [x] Script `cleanup_models.py` dọn dẹp các models Eliminated

---

## Phase B: Data Scale-up & Scraper Upgrade (Tuần 3-4)

> **Mục tiêu**: Mở rộng dữ liệu lên 10 năm, optimize pipeline
> **Ref**: FR-03 trong PRD

### Tasks

| Task | Mô tả | File target | Dependencies | Estimate |
|------|-------|------------|--------------|----------|
| **B.1** | Nâng cấp Scraper — Bulk scrape MB 2011-2020 | `src/data/sequence_scraper.py` | Không | 1 ngày |
| **B.2** | Nâng cấp Scraper — Bulk scrape MT/MN 2011-2020 | `src/data/sequence_scraper.py` | B.1 | 1 ngày |
| **B.3** | Batch prefetch Vanly API 10 năm × 3 regions | `src/astro/vanly_client.py` | B.1 | 2 ngày |
| **B.4** | Optimize `build_dataset()` — Index, chunk, lazy load | `src/strategy/feature_engineer.py` | B.1 | 1 ngày |
| **B.5** | Tạo `WalkForwardValidator` — 5 windows validation | `src/strategy/walk_forward_validator.py` | B.4 | 1.5 ngày |
| **B.6** | Tạo `RandomTimeSplitValidator` — Random mix validation | `src/strategy/random_split_validator.py` | B.4 | 1 ngày |
| **B.7** | Test validation pipeline — Re-eval top champions với 10Y data | — | B.5 + B.6 | 1 ngày |

**Deliverables Phase B:**
- [ ] DB chứa ≥ 10 năm data cho cả 3 miền MB, MT, MN (≥ 3,650 ngày/miền)
- [ ] Walk-Forward chạy 5 windows, output kết quả mỗi window
- [ ] Random Time-Split chạy được với random seed
- [ ] Double-confirm flow: Walk-Forward → Random-Split hoạt động

---

## Phase C: Auto-Evolution Orchestrator (Tuần 5-6)

> **Mục tiêu**: Xây dựng pipeline tự động hóa vòng đời model
> **Ref**: FR-02 trong PRD

### Tasks

| Task | Mô tả | File target | Dependencies | Estimate |
|------|-------|------------|--------------|----------|
| **C.1** | Tạo `EvolutionOrchestrator` Phase 1 (Evaluate) | `src/optimizer/evolution_orchestrator.py` | Phase A | 1 ngày |
| **C.2** | Tạo Phase 2 (Select) — Pick Champions, prune Eliminated | `evolution_orchestrator.py` | C.1 | 0.5 ngày |
| **C.3** | Tạo `DNABreeder` — Crossover + Mutation logic | `src/optimizer/dna_breeder.py` | C.1 | 2 ngày |
| **C.4** | Tạo Phase 3 (Breed) — Tích hợp Breeder vào Orchestrator | `evolution_orchestrator.py` | C.3 | 1 ngày |
| **C.5** | Tạo Phase 4 (Deploy) — Cập nhật Production Roster | `evolution_orchestrator.py` | C.4 | 0.5 ngày |
| **C.6** | Tích hợp APScheduler — Chu kỳ configurable (weekly/monthly) | Sửa `dinhso_engine.py` | C.5 | 0.5 ngày |
| **C.7** | Adaptive Criteria — Top xuất ngưỡng ranking mới sau mỗi N cycles (FR-05) | `evolution_orchestrator.py` | C.1 | 0.5 ngày |

**Deliverables Phase C:**
- [ ] `evolution_orchestrator.py` chạy 5 phases end-to-end (Evaluate → Select → Breed → Validate → Deploy)
- [ ] `dna_breeder.py` sinh được model mới từ DNA parents
- [ ] APScheduler tích hợp, frequency đọc từ `config/evolution_settings.json`
- [ ] Sau 4 cycles, hệ thống Top xuất ngưỡng ranking mới

---

## Phase D: Multi-Stream Activation (Tuần 7-8)

> **Mục tiêu**: Kích hoạt các module chưa chạy, mở rộng đa miền
> **Ref**: FR-02.5 trong PRD

### Tasks

| Task | Mô tả | File target | Dependencies | Estimate |
|------|-------|------------|--------------|----------|
| **D.1** | Audit & fix `trainer_de.py` — Kích hoạt module Top 2 | `src/strategy/trainers/trainer_de.py` | Phase C | 1.5 ngày |
| **D.2** | Audit & fix `trainer_top3_legacy.py` — Kích hoạt module 3 Center Digit | `src/strategy/trainers/trainer_top3_legacy.py` | Phase C | 1.5 ngày |
| **D.3** | Audit & fix `trainer_combo_legacy.py` — Kích hoạt module Combo | `src/strategy/trainers/trainer_combo_legacy.py` | Phase C | 1.5 ngày |
| **D.4** | Cross-Region breeding — MB DNA → MT, MN | `dna_breeder.py` | C.3 + D.1-D.3 | 1 ngày |
| **D.5** | Full integration test — Chạy 1 vòng Evolution hoàn chỉnh | — | D.1-D.4 | 1 ngày |

**Deliverables Phase D:**
- [ ] Ít nhất 3 modules mới (Top 2, Center Digit, Combo) sinh được model
- [ ] Cross-Region breeding tạo được model MT/MN từ MB DNA
- [ ] 1 vòng Evolution end-to-end chạy thành công

---

## Dependency Graph

```
Phase A (Report Card)
  ↓ (nền tảng đánh giá)
Phase B (Data Scale-up)     ← Có thể chạy song song với Phase A
  ↓ (cần data 10Y cho validation)
Phase C (Auto-Evolution)
  ↓ (cần Orchestrator)
Phase D (Multi-Stream)
```

---

## Checklist tổng hợp

- [x] **Phase A**: Model Report Card & Leaderboard
- [x] **Phase B**: Data Scale-up 10 năm + Walk-Forward + Random Split
- [ ] **Phase C**: Auto-Evolution Orchestrator
- [ ] **Phase D**: Multi-Stream Activation (Top 2, Center Digit, Combo)
- [ ] **Docs**: Cập nhật `.brain`, `checklist.md` sau mỗi phase
- [ ] **QA**: Chạy leaderboard cuối Sprint, so sánh trước/sau

---

> **Trạng thái**: ✅ PRD đã xác nhận (Q1-Q5). Sẵn sàng triển khai Phase A.
