---
title: Epic 8 — Hạ Tầng Dữ Liệu ClickHouse (Data Infra)
version: v1.1
date: 2026-07-03
status: CONDITIONAL
author: ABI Council (Updated after codebase review)
---

# Product Requirements Document: Epic 8 — ClickHouse Data Infra

> [!NOTE]
> **v1.1 Update (2026-07-03):** Cập nhật sau khi review codebase thực tế. Phát hiện 5 GAPs quan trọng đã được vá vào bản này.

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: ClickHouse Data Infrastructure Migration
**Goal**: Evaluate and potentially migrate the core quantitative time-series data backend from the existing `FeatureCacheManager` (Partitioned Parquet) to ClickHouse to achieve a > 5x performance improvement in data fetching and feature engineering matrix generation.
**Target Users**: Data Engineers, Quant Researchers

### User Stories (English)
- As a Data Engineer, I want to benchmark the REAL `FeatureCacheManager.get_cache()` vs ClickHouse on identical data, so that the comparison is apples-to-apples.
- As a Quant System, I want rapid column-oriented reads, so that the training engine doesn't bottleneck during hyperparameter optimization (CMA-ES Gym).

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Đánh giá và Di chuyển Hạ tầng Dữ liệu sang ClickHouse
**Mục tiêu**: Hệ thống V5 hiện tại sử dụng `FeatureCacheManager` (file `src/data/feature_cache.py`) để đọc Parquet. Đây là lớp dữ liệu **THỰC TẾ** cần được benchmark — không phải một script đơn giản `pd.read_parquet`. Nếu ClickHouse nhanh hơn 5x, mới tiến hành Migration. Ngược lại, đóng Epic.
**Đối tượng sử dụng**: Kỹ sư Dữ liệu, Hệ thống Machine Learning.

---

## 3. Technical Requirements (English - For AI)

### Codebase Architecture (Trạng thái thực tế hiện tại)

> [!IMPORTANT]
> Phải đọc kỹ phần này trước khi implement. Đây là sơ đồ lớp dữ liệu **thực tế trong production**.

```
Pipeline Data Flow (hiện tại):
  FetchDataNode (v5_nodes.py) [MOCK - chưa implement]
       ↓
  FeatureCacheManager (src/data/feature_cache.py) [PRODUCTION - đang hoạt động]
       ↓ pd.read_parquet / df.to_parquet (pyarrow engine, float32, partition by year)
       ↓
  PartitionGuardedLoader (src/data/partition_loader.py) [PRODUCTION - Data Leakage Guard]
```

**Không có** `BaseDataClient` interface, `ParquetAdapter`, hay bất kỳ abstraction layer nào ở trên.

### Functional Requirements
**REQ-F-001**: Implement a `ClickHouseBenchmark` script using **the REAL `FeatureCacheManager.get_cache()`** as the Parquet Baseline.
**REQ-F-002**: Benchmark data MUST be persisted to disk as `.parquet` (pyarrow, Snappy compression, float32) AND inserted into ClickHouse BEFORE timing starts. Read-only phase is timed.
**REQ-F-003**: Migration SHALL ONLY PROCEED if the benchmark logs confirm a `ratio > 5.0`.
**REQ-F-004**: Benchmark script MUST call `loader.unlock_for_live_evaluation()` on `PartitionGuardedLoader` to bypass the Data Leakage Guard for dummy benchmark data (không phải production data thật).

### Decision Gate (Benchmark Result Policy)

| Kết quả Benchmark | Quyết định |
|---|---|
| `ratio < 2.0x` | ✅ **Đóng Epic 8**. Giữ Parquet. Không migrate. |
| `2.0x ≤ ratio < 5.0x` | 🟡 **Defer**. Ghi nhận, tái đánh giá khi data volume tăng 10x. |
| `ratio ≥ 5.0x` | 🟢 **Tiến hành Migration** (V5-8.2). |

### Fallback / Rollback Policy
Để tránh Single Point of Failure (Outage toàn hệ thống nếu ClickHouse down):
- `ClickHouseAdapter` phải implement cùng interface gọi như `FeatureCacheManager` (không đổi signature).
- Nếu ClickHouse không phản hồi trong 3 giây → `FetchDataNode` tự động fallback về `FeatureCacheManager`.
- Fallback được ghi log: `WARN: ClickHouse timeout, falling back to FeatureCacheManager (Parquet)`.

---

## 4. Feature Breakdown

### 4.1 V5-8.0: Infrastructure Bootstrap (Prerequisite)
**Mô tả**: Dựng ClickHouse server trước khi benchmark.
- **Acceptance Criteria**:
  - [ ] AC1: Tạo `docker/docker-compose.clickhouse.yml` với image `clickhouse/clickhouse-server:latest`.
  - [ ] AC2: File README ghi lệnh: `docker-compose -f docker/docker-compose.clickhouse.yml up -d`.
- **Estimation**: XS (2 giờ)

### 4.2 V5-8.1: Benchmark Suite (Apples-to-Apples)
**Story**: As an Engineer, I want to stress-test `FeatureCacheManager` (Parquet) vs ClickHouse with identical data.
- **Acceptance Criteria**:
  - [ ] AC1: Script tạo 1M rows dummy data (cùng schema với feature matrix thực: float32, có `year` column).
  - [ ] AC2: Dummy data được **ghi ra .parquet trên đĩa** bằng pyarrow, Snappy compression.
  - [ ] AC3: Dummy data được **INSERT vào ClickHouse** cùng lúc.
  - [ ] AC4: Benchmark đo thời gian đọc qua `FeatureCacheManager.get_cache()` và `ClickHouseClient.read()`.
  - [ ] AC5: Script gọi `PartitionGuardedLoader.unlock_for_live_evaluation("Benchmark")` để bypass Data Leakage Guard.
  - [ ] AC6: Output là bảng: `| Backend | Read Latency (ms) | Ratio |`.
- **Estimation**: S (1 ngày)

### 4.3 V5-8.2: Data Adapter Migration (If Approved by Decision Gate)
**Story**: As a System, I want `FetchDataNode` to read from ClickHouse with automatic fallback.
- **Acceptance Criteria**:
  - [ ] AC1: Tạo `ClickHouseAdapter` có cùng public method `get_cache(cache_key: str) -> pd.DataFrame`.
  - [ ] AC2: `FetchDataNode` trong `v5_nodes.py` được implement thực sự (thay thế mock hiện tại), tích hợp cả `FeatureCacheManager` và `ClickHouseAdapter`.
  - [ ] AC3: Fallback tự động về `FeatureCacheManager` nếu ClickHouse timeout > 3 giây.
  - [ ] AC4: Unit test với mock ClickHouse client.
- **Estimation**: S (1 ngày)

---

## 5. Non-Functional Requirements
- **NFR-P01 (Performance — Target)**: Querying a 10-year feature matrix SHOULD achieve < 1 second. *Baseline được xác định từ kết quả Benchmark V5-8.1. Target này chỉ có giá trị sau khi Benchmark chạy xong.*
- **NFR-O01 (Operations)**: Chỉ ClickHouse **server** chạy qua Docker. Python client (`clickhouse-driver`) cài qua `pip` bình thường, không ảnh hưởng Python environment hiện tại.
- **NFR-R01 (Reliability)**: `FetchDataNode` phải tự động fallback về `FeatureCacheManager` (Parquet) nếu ClickHouse timeout > 3 giây.
- **NFR-D01 (Data Integrity)**: Benchmark script PHẢI bypass `PartitionGuardedLoader` một cách rõ ràng và có kiểm soát, không vi phạm partition boundary của production data.

---

## 6. Gap Analysis vs. Original Plan (v1.0)

| Gap # | Mô tả | Mức độ | Đã vá? |
|---|---|---|---|
| GAP-1 | `BaseDataClient`/`ParquetAdapter` chưa tồn tại | 🔴 Critical | ✅ Thay bằng `FeatureCacheManager` interface |
| GAP-2 | Thiếu `docker-compose.yml` bootstrap | 🟡 Major | ✅ Thêm V5-8.0 |
| GAP-3 | Benchmark data không được persist xuống đĩa trước | 🔴 Critical | ✅ AC2-AC3 của V5-8.1 |
| GAP-4 | Benchmark đo sai class (dùng `pd.read_parquet` thô thay vì `FeatureCacheManager`) | 🔴 Critical | ✅ AC4 của V5-8.1 |
| GAP-5 | Benchmark sẽ bị block bởi `PartitionGuardedLoader` | 🟡 Major | ✅ AC5 của V5-8.1 |

---

## 7. Approval Sign-Off
- [ ] Product Manager: ABI Council - Date: 2026-07-03
- [ ] Tech Lead: Architect - Date: 2026-07-03
