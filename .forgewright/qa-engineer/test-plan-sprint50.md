# Test Plan: Sprint 50 — Polars Engine Modernization & Swarm ML Evolution

**Date:** 2026-08-18  
**Scope:** Sprint 50 Backlog (Swarm Sub-Champion Extractor, Euclidean Diversity Clustering, Polars Vectorized Consensus Matrix, Payload Guardrail, Registry Exporter)  
**Target Coverage:** ≥ 95% for new modules  

---

## 1. Test Matrix & Objectives

| Test Suite | File Path | Objective | Target Metric |
|---|---|---|:---:|
| **Swarm Extractor Unit** | `tests/unit/test_swarm_subchampion_extractor.py` | Kiểm tra quét SQLite DBs, tính ma trận khoảng cách chuẩn hóa, và lọc đa dạng Greedy Max-Min. | 100% Pass |
| **M8 Consensus Features** | `tests/unit/test_m8_swarm_consensus.py` | Kiểm tra nạp registry 500 agents, tính toán Shannon entropy, tiered weighted vote counts và cross-consensus. | 100% Pass |
| **Allocator Swarm Structure** | `tests/unit/test_a_allocator_swarm.py` | Kiểm tra khởi tạo AllocatorTrainer và nạp OOF feature matrix không bị rò rỉ dữ liệu. | 100% Pass |
| **Polars Cache Compatibility** | `tests/test_polars_cache.py` | Đảm bảo đọc/ghi Parquet ZSTD bằng Polars tương thích 100% và không làm mất cột. | 100% Pass |
| **Taxonomy Guard Scrub** | `tools/taxonomy_guard.py` | Đảm bảo 0% từ vựng nhạy cảm trong mã nguồn và tài liệu kỹ thuật. | 0 Vi phạm |

---

## 2. 6-Layer Verification Strategy

1. **Layer 1 (Environment):** Verify Polars v1.43.2+, PyArrow, SQLite3, Optuna connectors.
2. **Layer 2 (Security & Payload Guard):** Verify `STAGING_IGNORE_PATTERNS` excludes `*.parquet` and swarm registries to prevent Cloud upload timeout (HTTP 408).
3. **Layer 3 (Data Contracts):** Verify schema of `cache/swarm_subchampions_registry.json` and `cache/swarm_predictions.parquet`.
4. **Layer 4 (Test Execution):** Execute all unit tests and verify assertions.
5. **Layer 5 (Quality Metrics):** Verify zero parameter collinearity (diversity distance > 0.5) and sub-second DB parsing.
6. **Layer 6 (Architecture Alignment):** Verify adherence to Sprint 50 Plan v1.3.0 and ABI Global Rules.
