---
title: Epic 11 — Unified Report Schema (READ_ONLY)
version: v2.0 (Đã sửa lỗi Kiến trúc sau Council Review)
date: 2026-07-02
status: APPROVED — Sẵn sàng Implement
author: ABI Council Review
refs:
  - docs/analysis/features/v5-pb-master.md (Epic 11, dòng 220-225)
  - src/data/database.py (ModelSignal, DailyDraw — hiện có)
  - src/data/stake_audit_log.py (StakeAuditLog — JSONL file, KHÔNG phải DB)
---

# PRD: Epic 11 — Unified Report Schema (v2.0)

## 1. Feature Overview (English — For AI Agent)

**Feature Name**: Unified 3-Tier Report Architecture (READ_ONLY)  
**Goal**: Build a fully-decoupled, read-only reporting layer that generates daily Ops and
CIO reports by querying **only existing database tables** (`ModelSignal`, `DailyDraw`)
and the existing `stake_audit.jsonl` file.  
**CRITICAL CONSTRAINT**: Scripts under `src/scripts/report_*.py` MUST NOT import
`xgboost`, `optuna`, `sklearn`, or any ML library.  
**Target Users**: System Operators (Ops), Chief Investment Officers (CIO)

### User Stories (English)
- As an Ops Admin, I want a daily health report showing Model win-rate (7-day trailing),
  signal count, and any PENDING signals older than 2 days, so I can spot drift early.
- As a CIO, I want a capital exposure report showing active Kelly allocations, total
  daily stake, and drawdown since last reset, so I can make stop/go decisions without
  reading logs.
- As a Developer, I want an automated test that asserts `import xgboost` is absent from
  report scripts, so the decoupling constraint is enforced via CI.

---

## 2. Mô Tả Tính Năng (Vietnamese — For Developers)

**Tên tính năng**: Cấu trúc báo cáo thống nhất 3 tầng (READ_ONLY)

**Mục tiêu**: Tách biệt HOÀN TOÀN hệ thống Báo cáo khỏi ML Inference.
Không bao giờ gọi `model.predict()` hay load file `.json` model trong script báo cáo.
Tất cả dữ liệu phải lấy từ SQLite DB hoặc từ file `.jsonl` đã có.

**Council Fix — Lỗi Ảo giác Database đã được vá**:  
Phiên bản v1 của Plan tham chiếu tới các bảng `audit_logs` và `regime_status` không tồn
tại. Phiên bản v2 này sửa như sau:

| Nguồn dữ liệu | Trạng thái | Dùng cho |
|---|---|---|
| `table_model_signals` (ModelSignal) | ✅ Đã có trong DB | Win-rate, PnL, Status |
| `daily_draws` (DailyDraw) | ✅ Đã có trong DB | Kết quả thực tế lottery draw |
| `logs/stake_audit.jsonl` (StakeAuditLog) | ✅ Đã có (file JSONL) | Kelly audit, Capital exposure |
| `audit_logs` DB table | ❌ Chưa tồn tại — CẦN TẠO (Task V5-11.0) | Lịch sử vận hành |
| `regime_status` DB table | ❌ Chưa tồn tại — Hoãn sang Epic 10 | CIO directives |

**Quyết định kiến trúc**: Tầng CIO Report (V5-11.2) **TRONG GIAI ĐOẠN NÀY** sẽ đọc
từ `stake_audit.jsonl` thay vì từ DB `regime_status` (table đó thuộc phạm vi Epic 10).
Khi Epic 10 hoàn thành, chỉ cần swap data source — không cần viết lại logic report.

---

## 3. Technical Requirements (English — For AI)

### Functional Requirements
**REQ-F-001**: Create DB table `AuditLog` in `src/data/database.py` to persist key
operational events (model promoted, gene updated, pipeline error) — written by
existing pipeline scripts, read by report.  
**REQ-F-002**: Create `src/scripts/report_ops.py` — reads `ModelSignal` + `AuditLog`
to compute and format Ops Report.  
**REQ-F-003**: Create `src/scripts/report_cio.py` — reads `ModelSignal` + parses
`logs/stake_audit.jsonl` to compute capital exposure summary.  
**REQ-F-004**: Create `tests/test_report_decoupling.py` — uses `ast.parse` + `grep`
to assert zero ML imports in report scripts.  
**REQ-F-005**: Both report scripts MUST call `TelegramNotifier.send_telegram_alert()`
at the end. If Telegram fails, script exits 0 (non-blocking) but logs the error.

### AuditLog Schema (New Table — Task V5-11.0)
```python
class AuditLog(Base):
    __tablename__ = 'audit_log'
    id         = Column(Integer, primary_key=True, autoincrement=True)
    timestamp  = Column(DateTime, default=datetime.utcnow, index=True)
    event_type = Column(String(30), index=True)  # PIPELINE_START, GENE_PROMOTED, INFERENCE_ERROR, MODEL_PROMOTED
    stream     = Column(String(20), nullable=True) # match2, top2...
    detail     = Column(Text)                       # JSON string (arbitrary payload)
```

### Ops Report — Data Contracts
```
OpsReport {
  date: str
  trailing_7d_win_rate: float   # from ModelSignal WHERE date >= -7d AND status IN (WIN, LOSE)
  total_signals_today: int      # from ModelSignal WHERE date = today
  pending_old_signals: int      # from ModelSignal WHERE status = PENDING AND date < -2d
  recent_audit_events: list[str] # from AuditLog (last 10 entries)
}
```

### CIO Report — Data Contracts
```
CIOReport {
  date: str
  active_streams: list[str]          # streams with signals today
  total_kelly_fraction: float         # parsed from stake_audit.jsonl (latest entry)
  drawdown_30d: float                 # from ModelSignal: sum(actual_pnl) last 30 days
  top_performing_stream: str          # stream with highest win_rate last 7d
  warning_flags: list[str]            # e.g. "PENDING signals > 48h detected"
}
```

### Non-Functional Requirements
- **NFR-P01**: Report generation (query + format) < 2 seconds.
- **NFR-D01**: `grep -rn "import xgboost" src/scripts/report_*.py` MUST return empty.
- **NFR-D02**: If DB is unavailable, script MUST send a fail-safe alert via Telegram
  instead of silently dying.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese)

### Luồng thực thi hàng ngày

```
18:15 — ML Inference chạy xong, ghi ModelSignal vào DB
        ↓
18:30 — Cronjob kích hoạt report_ops.py
  → Query ModelSignal (7 ngày gần nhất)
  → Query AuditLog (10 sự kiện mới nhất)
  → Format OpsReport → gửi Telegram channel Ops
        ↓
18:31 — Cronjob kích hoạt report_cio.py
  → Query ModelSignal (30 ngày gần nhất)
  → Parse stake_audit.jsonl (dòng cuối cùng = allocation hôm nay)
  → Format CIOReport → gửi Telegram channel CIO
```

### Quy tắc nghiệp vụ

- **BR-1**: Cả 2 script báo cáo phải tự handle exception và KHÔNG ĐƯỢC crash làm hỏng
  pipeline inference. Bắt lỗi, gửi alert, rồi `sys.exit(0)`.
- **BR-2**: `AuditLog` phải được pipeline inference tự ghi khi: khởi động, khi có lỗi
  Subagent, khi Champion Gene được promote.
- **BR-3**: Report về `regime_status` (CIO Directives: AMPLIFY, BENCH...) hoãn sang Epic 10.
  Khi Epic 10 xong chỉ cần thêm 1 section mới vào `report_cio.py`.

---

## 5. Success Metrics

| KPI | Target |
|---|---|
| Report generation time | < 2 giây |
| ML library decoupling check | `grep "import xgboost" src/scripts/report_*.py` → rỗng |
| Telegram notification success rate | > 95% (phụ thuộc mạng) |
| AuditLog populated daily | `SELECT COUNT(*) FROM audit_log WHERE date(timestamp) = date('now')` > 0 |

---

## 6. Feature Breakdown — Bite-Sized Tasks

### US-000: DB Schema Update — AuditLog (V5-11.0) ← PHẢI LÀM TRƯỚC
- **Story**: As a Developer, I need the `AuditLog` table before any report can read it.
- **Acceptance Criteria**:
  - [x] AC1: Thêm class `AuditLog(Base)` vào `src/data/database.py`.
  - [x] AC2: Chạy `init_db()` không lỗi, bảng `audit_log` xuất hiện trong `dinhso.db`.
  - [x] AC3: Thêm 1 hàm `write_audit_event(event_type, stream, detail)` vào `database.py`.
  - [x] AC4: Gọi `write_audit_event("PIPELINE_START", None, ...)` trong `v5_graph_runner.py`.

### US-001: Ops Report Generator (V5-11.1)
- **Story**: As an Ops Admin, I want a script that queries ModelSignal and AuditLog.
- **Acceptance Criteria**:
  - [x] AC1: `src/scripts/report_ops.py --dry-run` in ra OpsReport ra stdout mà không crash.
  - [x] AC2: Tính đúng win-rate 7 ngày: `wins / (wins + losses)` với `status IN ('WIN', 'LOSE')`.
  - [x] AC3: Phát hiện và liệt kê `PENDING` signals quá 48 giờ vào `warning_flags`.
  - [x] AC4: Gửi Telegram. Nếu Telegram lỗi, `sys.exit(0)` + in cảnh báo — KHÔNG raise exception.

### US-002: CIO Report Generator (V5-11.2)
- **Story**: As a CIO, I want a capital exposure summary from audit log.
- **Acceptance Criteria**:
  - [x] AC1: `src/scripts/report_cio.py --dry-run` in ra CIOReport ra stdout mà không crash.
  - [x] AC2: Parse đúng `logs/stake_audit.jsonl`, lấy dòng cuối cùng, trích xuất `kelly_fraction`.
  - [x] AC3: Tính `drawdown_30d` từ `ModelSignal.actual_pnl` 30 ngày gần nhất.
  - [x] AC4: Gửi Telegram channel riêng (nếu có config), hoặc cùng kênh Ops.

### US-003: Decoupling Verification Test (V5-11.3)
- **Story**: As a QA, I want automated enforcement of the no-ML-import rule.
- **Acceptance Criteria**:
  - [x] AC1: `tests/test_report_decoupling.py` dùng `ast.parse()` kiểm tra `report_ops.py`
         và `report_cio.py` không có `import xgboost`, `import sklearn`, `import optuna`.
  - [x] AC2: Test pass bằng `pytest tests/test_report_decoupling.py`.
