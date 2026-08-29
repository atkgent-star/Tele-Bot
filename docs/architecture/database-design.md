---
title: Database Design & Partition Quarantine Architecture
description: Thiết kế cơ sở dữ liệu SQLite WAL, Parquet Matrix và cơ chế phân vùng cách ly (Vault Quarantine)
keywords: [database, sqlite, wal, parquet, partition-manifest, vault-quarantine]
robots: index, follow
---

# 🗄️ Thiết Kế Cơ Sở Dữ Liệu & Phân Vùng Dữ Liệu

> **Metadata**:
> - **Hệ Quản Trị**: SQLite 3 (WAL mode) & Apache Parquet (PyArrow)
> - **Vị Trí Lưu Trữ**: `dinhso.db`, `cache/features/`, `src/data/partition_manifest.json`
> - **Mục Tiêu**: Hiệu năng đọc đa luồng cao, kiểm toán phân vùng không rò rỉ (Zero Leakage)

---

## 🏗️ 1. Cấu Trúc Bảng Dữ Liệu Chính (SQLite `dinhso.db`)

Hệ thống sử dụng SQLite với chế độ **WAL (Write-Ahead Logging)** tuân thủ mô hình **1 Writer - Many Readers**.

```sql
-- 1. Bảng Kết quả Match Lịch sử (10+ năm)
CREATE TABLE IF NOT EXISTS lottery_results (
    draw_date TEXT PRIMARY KEY,          -- Định dạng ISO: YYYY-MM-DD
    special_prize TEXT NOT NULL,         -- Giải đặc biệt (5 chữ số)
    first_prize TEXT NOT NULL,           -- Giải nhất
    second_prizes TEXT NOT NULL,         -- Giải nhì (JSON list)
    third_prizes TEXT NOT NULL,          -- Giải ba (JSON list)
    fourth_prizes TEXT NOT NULL,         -- Giải tư (JSON list)
    fifth_prizes TEXT NOT NULL,          -- Giải năm (JSON list)
    sixth_prizes TEXT NOT NULL,          -- Giải sáu (JSON list)
    seventh_prizes TEXT NOT NULL,        -- Giải bảy (JSON list)
    head_tail_stats TEXT                 -- Thống kê đầu/đuôi loto (00-99)
);

-- 2. Bảng Tín hiệu Lịch sử & Dự Báo (Signal History)
CREATE TABLE IF NOT EXISTS daily_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draw_date TEXT NOT NULL,
    stream_name TEXT NOT NULL,           -- match2, top2, combo2, combo3, v.v.
    recommended_numbers TEXT NOT NULL,   -- Danh sách số được chọn (JSON)
    stake_fraction REAL NOT NULL,        -- Tỷ lệ vốn hiệu dụng (0.0 -> 0.15)
    leverage_mode TEXT NOT NULL,         -- NO_TRADE, BALANCED, SNIPER_OVERDRIVE, DEFENSIVE
    hit_count INTEGER DEFAULT 0,         -- Số nháy Hit thực tế
    pnl_amount REAL DEFAULT 0.0,         -- Lợi nhuận/Thua lỗ thực tế (VND)
    audit_metadata TEXT,                 -- Trạng thái DSR, Circuit Breaker, Divergence
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(draw_date, stream_name)
);

-- 3. Bảng Quản Trị Vốn & Trạng Thái Circuit Breaker
CREATE TABLE IF NOT EXISTS risk_governor_state (
    stream_name TEXT PRIMARY KEY,
    current_drawdown_pct REAL NOT NULL,
    peak_bankroll REAL NOT NULL,
    current_bankroll REAL NOT NULL,
    is_shadow_mode INTEGER DEFAULT 0,    -- 1 nếu đang ở chế độ chạy Shadow (Shadow Mode)
    last_trip_date TEXT,
    consecutive_normal_days INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 📦 2. Phân Vùng Dữ Liệu & Bản Kê Partition Manifest

Tệp [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json) là **Nguồn Sự Thật Duy Nhất (Single Source of Truth)** phân chia dữ liệu toàn hệ thống thành 3 khu vực:

```json
{
  "train_blocks": ["B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B9"],
  "holdout_blocks": ["B10"],
  "vault_holdout_blocks": ["B11"],
  "vault_start_date": "2026-04-18",
  "blocks_definition": {
    "B1":  { "start": "2015-01-01", "end": "2016-04-18", "type": "train" },
    "B2":  { "start": "2016-04-19", "end": "2017-04-18", "type": "train" },
    "B10": { "start": "2025-04-19", "end": "2026-04-17", "type": "holdout" },
    "B11": { "start": "2026-04-18", "end": "2026-08-18", "type": "vault" }
  }
}
```

### 🔒 Quy Tắc Bảo Vệ Vùng Cấm (The Vault Quarantine)
* **Khu vực `train_blocks`**: Dành riêng cho huấn luyện mô hình và Combinatorial Purged Cross-Validation (CPCV).
* **Khu vực `holdout_blocks` (B10)**: Dành riêng cho vòng sát hạch Out-of-Sample (OOS) độc lập.
* **Khu vực `vault_holdout_blocks` (B11 - The Vault)**: **VÙNG CẤM TUYỆT ĐỐI**. Không bất kỳ thuật toán huấn luyện nào được phép chạm vào tập dữ liệu này. Chỉ duy nhất Module Kiểm Toán Độc Lập (`ml-audit`) được phép đọc sau khi mô hình đã đóng băng trọng số.

---

## ⚡ 3. Tối Ưu Hóa Bộ Nhớ Đệm Parquet (Feature Matrix)

* Các vector đặc trưng 33 chiều (Tần suất, Chu kỳ, Vạn Lý, Quẻ Mai Hoa, Thiên Văn Astro) được tiền tính toán (pre-computed) và lưu dưới dạng file nén **Apache Parquet Snappy** trong `cache/features/`.
* Định dạng Parquet cho phép đọc theo cột (Columnar Projection) cực nhanh: thời gian tải 10 năm dữ liệu chỉ mất **< 150ms**.
