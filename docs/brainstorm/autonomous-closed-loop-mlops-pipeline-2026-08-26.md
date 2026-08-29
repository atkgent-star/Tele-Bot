# 🧠 MASTER DESIGN SPEC & BLUEPRINT: HỆ SINH THÁI AUTO-TRAIN TO LIVE TRADE TRỌN GÓI (CLOSED-LOOP MLOPS v3.0)

> **Mã kế hoạch:** `MLOPS-AUTONOMOUS-LOOP-v3.0`  
> **Phiên bản:** `v2.0 (Council Production-Ready Edition)`  
> **Ngày cập nhật:** 2026-08-26  
> **Tác giả:** Hội Đồng Kiến Trúc AI Build Integration (ABI Engine) & Claude Review Council  
> **Mục tiêu cốt lõi:** Thiết lập quy trình tự động hóa khép kín 8 chặng từ Auto Train (Local/Cloud), Thẩm định độc lập (Reality Gap & 8 Chỉ số Tài chính), Báo cáo & Thông báo Telegram, Phê duyệt An toàn (Human-in-the-Loop) đến Tự động Thăng hạng và Sinh số Live Trading với State Machine chống crash, Idempotency FileLock và Integration Test Gate.

---

## 📌 1. BÀI TOÁN & TẦM NHÌN (PROBLEM STATEMENT & VISION)

### 1.1. Hiện Trạng & 13 Khoảng Trống (Gaps) Đã Rà Soát Thực Tế
Qua rà soát mã nguồn thực tế tại các tệp `hub_client.py`, `auto_mlops.py`, `run_post_training.py`, `base_stream_trainer.py`, `quality_gate.py`, và `model_inference.py`, Hội đồng đã bóc tách 13 điểm nghẽn:

| # | Gap | Mức độ | File / Thành phần | Bản chất kỹ thuật & Rủi ro |
|---|-----|--------|-------------------|-----------------------------|
| **1** | Hardcode thời gian 12:46 | 🔴 CRITICAL | `run_post_training.py:19` | Dùng `time.sleep()` cố định, nếu train ngoài giờ hoặc local train thì pipeline chết đứng không bao giờ chạy inference. |
| **2** | Thiếu trigger sau promote | 🔴 CRITICAL | `hub_client.py:468` | Sau khi tải artifact và promote champion, không hề có lệnh gọi làm mới `holdout_results.json` và kích hoạt inference. |
| **3** | Audit & Promote tách rời | 🔴 CRITICAL | `quality_gate.py` | Chỉ kiểm tra PnL theo tên file và smoke test nạp model, hoàn toàn bỏ qua Max DD, ROE, WinRate 8 chỉ số trước khi copy vào production. |
| **9** | Không có State Machine | 🔴 CRITICAL | `src/mlops/pipeline_state.py` *(New)* | Chuỗi subprocess rời rạc, crash ở giữa thì không biết đang ở đâu, gây chạy trùng hoặc kẹt pipeline dở dang. |
| **10** | Thiếu Idempotency & Atomic Write | 🔴 CRITICAL | `filelock` & `_atomic_write` | Callback gửi trùng (retry) gây race condition, ghi đè file JSON làm hỏng cấu trúc (`JSONDecodeError`). |
| **4** | `holdout_results.json` stale | 🟡 HIGH | `report_mlops_v2_top10.py` | Dữ liệu bảng xếp hạng không được tự động tính lại sau khi có champion mới, downstream đọc model cũ. |
| **5** | Copytree không lọc extension | 🟡 HIGH | `auto_mlops.py:180` | Dùng `shutil.copytree` không lọc bỏ `*.jsonl` OOS Audit nặng hàng trăm MB, nguy cơ phình payload Kaggle HTTP 408. |
| **6** | Local Train thiếu post-train hook | 🟡 HIGH | `base_stream_trainer.py` | Huấn luyện cục bộ xong chỉ lưu file mà không kích hoạt chu trình kiểm định & inference tự động. |
| **11** | Rollback chưa xử lý crash | 🟡 HIGH | `model_inference.py` | Model mới copy vào `models_champion/` nhưng pipeline crash giữa chừng $\to$ Inference vẫn nạp nhầm model chưa kiểm định. |
| **12** | Thiếu Integration Test E2E | 🟡 HIGH | `tests/test_champion_pipeline_e2e.py` *(New)* | Chưa có test harness mô phỏng end-to-end sandbox để kiểm tra crash-resilience và idempotency trước khi merge. |
| **7** | Audit FAIL không auto-quarantine | 🟢 MEDIUM | `daily_champion_auditor.py` | Model kiểm toán thất bại chỉ bắn Telegram alert mà không tự động gỡ tick trong `config/trade_champions.json`. |
| **8** | Reality Gap chưa tích hợp | 🟢 MEDIUM | `live_backtest_divergence_monitor.py` | Thiếu so sánh ở mức Gene (Kelly, thr_pct, MaxDD) giữa ML kỳ vọng và Sandbox Live 90 ngày. |
| **13** | Alert Fatigue | 🟢 MEDIUM | `src/mlops/alert_manager.py` *(New)* | Bắn quá nhiều thông báo lẻ tẻ làm loãng cảnh báo đỏ quan trọng; cần cơ chế gom cụm 15 phút. |

---

## 🔄 2. QUY TRÌNH 8 BƯỚC KHÉP KÍN (CLOSED-LOOP PIPELINE)

```mermaid
flowchart TD
    subgraph STAGE_1 ["1. HUẤN LUYỆN (LOCAL & CLOUD)"]
        A1[Scheduler / Manual Trigger] -->|Local Train| A2[BaseStreamTrainer]
        A1 -->|Cloud Train| A3[Hub Client / CGH Shards]
    end

    subgraph STAGE_2_3 ["2 & 3. ARTIFACT INGESTION & QUALITY GATE"]
        A2 & A3 --> B1[packaging_utils / Filter 50MB]
        B1 --> B2[Pre-Promote Audit 8 Chỉ Số]
        B2 --> B3{Quality Gate Passed?}
        B3 -- NO --> B4[Bỏ qua / Lưu Cemetery]
        B3 -- YES --> B5[Promote vào models_champion/]
    end

    subgraph STAGE_4_5_6 ["4, 5 & 6. POST-PROMOTE PIPELINE (STATE MACHINE)"]
        B5 --> C0[Lock Champion Hash]
        C0 --> C1[Stage 1: Holdout Refresh]
        C1 --> C2[Stage 2: Daily Financial Audit]
        C2 --> C3{Audit Status?}
        C3 -- FAIL --> C4[Auto-Quarantine & Alert Red]
        C3 -- PASS/WARN --> C5[Stage 4: ML Inference Runner]
        C5 --> C6[Cập nhật dinhso.db & Gửi Telegram]
    end
```

---

## ⚙️ 3. PRE-IMPLEMENT SPECIFICATIONS (6 QUY CHUẨN KỸ THUẬT CỐT LÕI)

### SPEC-1: Quy Chuẩn Nhận Diện `champion_hash`
- **Quy tắc**: `champion_hash` được lấy trực tiếp từ `gene_hash` ở đuôi tên file Champion: `MB_{module}_{stream}_win_{pnl}_{gene_hash}.{ext}`.
- **Hàm xử lý**:
```python
import os, re, hashlib

def extract_champion_hash(file_path: str) -> str:
    fname = os.path.basename(file_path)
    m = re.search(r"_win_\d+_([a-zA-Z0-9]+)\.(json|pkl|joblib)$", fname)
    if m:
        return m.group(1)
    return hashlib.md5(fname.encode()).hexdigest()[:12]
```

### SPEC-2: Hàm Dò Ngược `_hash_to_model_name()`
- **Mục tiêu**: Từ `champion_hash`, tìm ra tên model đầy đủ (stem) để phục vụ việc đọc `_audit.json` và cấu hình cách ly:
```python
from pathlib import Path

def _hash_to_model_name(champion_hash: str, root_dir: str = ".") -> str:
    champ_dir = Path(root_dir) / "models_champion"
    for f in champ_dir.glob(f"*{champion_hash}*_threshold.json"):
        return f.name.replace("_threshold.json", "")
    for f in champ_dir.glob(f"*{champion_hash}*"):
        if f.suffix in {".json", ".pkl", ".joblib"}:
            stem = f.stem
            for suffix in ["_threshold", "_encode_maps", "_audit", "_equity_curve",
                           "_xai_importance", "_calibration", "_macro_only"]:
                stem = stem.replace(suffix, "")
            return stem
    raise ValueError(f"Không tìm thấy model với champion_hash='{champion_hash}' trong models_champion/")
```

### SPEC-3: Bổ Sung Return Value & Threading Cho `_save_swarm_champion_with_audit()`
- **Vấn đề**: `base_stream_trainer.py:1150` không trả về giá trị khiến caller không biết có champion mới để kích hoạt pipeline.
- **Giải pháp**:
  - Cuối hàm `_save_swarm_champion_with_audit()`, thêm: `return champion_path, gene_hash`.
  - Tại 2 vị trí gọi hàm (dòng 1413 và 2021), kích hoạt hook trong **Daemon Background Thread** để không làm nghẽn tiến trình train:
```python
result = self._save_swarm_champion_with_audit(oos_pnl, oos_log_real, gene, df_full, len(folds), schema_hash, gene_hash=gene_hash)
if result:
    _champ_path, _champ_hash = result
    try:
        from src.mlops.post_promote_hook import run_post_promote_hook
        import threading
        threading.Thread(target=run_post_promote_hook, args=(_champ_hash,), daemon=True, name=f"hook-{_champ_hash[:8]}").start()
    except Exception as _hook_err:
        logger.warning(f"[LOCAL TRAIN] Post-promote hook không kích hoạt được: {_hook_err}")
```

### SPEC-4: Chữ Ký Hàm `run_pre_promote_audit()`
- **Vị trí**: `src/scripts/audit_champion_gene.py`.
- **Đặc tính**: Chạy nhanh trong bộ nhớ (timeout 30s), đọc `_threshold.json` và `_oos_audit.jsonl` để kiểm tra độ vênh trước khi copy:
```python
def run_pre_promote_audit(candidate_json_path: str, oos_audit_jsonl_path: str, timeout_seconds: int = 30) -> dict:
    """
    Returns:
        {
            "production_safe": bool,  # False nếu PnL lệch > 15% hoặc WinRate lệch > 10%
            "status": "PASS" | "WARN" | "FAIL",
            "bug_patterns": list[str],
            "max_diff_pct": float
        }
    """
```

### SPEC-5: Test Harness & Fixtures Cho `test_champion_pipeline_e2e.py`
- Xây dựng 4 test case độc lập:
  1. `test_state_machine_happy_path`: Xác nhận chuyển trạng thái `pending -> running -> done` qua 4 stages.
  2. `test_atomic_write_no_orphan_tmp`: Đảm bảo `_atomic_write` không để lại file `.tmp` mồ côi.
  3. `test_idempotency_no_double_alert`: Gọi hook 2 lần song song chỉ chạy 1 lần và không bắn alert Telegram trùng.
  4. `test_default_safe_gate_blocks_unfinished_champion`: `is_champion_trade_ready()` chặn nạp model khi pipeline chưa done.

### SPEC-6: Quản Lý Phụ Thuộc `filelock` & Polling Endpoint
- Thêm `filelock>=3.13.0` vào `requirements.txt`.
- `run_post_training.py` truy vấn trạng thái job qua Hub endpoint: `GET /api/v1/jobs/{job_id}/status`.
- Điểm inject trong `hub_client.py`: Ngay sau dòng 468 (`promoted_count += 1`).

---

## 📅 4. KẾ HOẠCH TRIỂN KHAI THEO 5 SPRINTS (ROADMAP)

```
Sprint 0 (Nền tảng An toàn: State Machine + FileLock + Trade Gate)
   ↓
Sprint A (Critical Fixes: Post-Promote Hook + Pre-Audit + Event-Driven)
   ↓
Sprint A.5 (Test Gate: E2E Integration Test Suite — Bắt buộc PASS 100%)
   ↓
Sprint B (High-Level Alignment: Shared Packaging Utils + Local Train Hook)
   ↓
Sprint C (Hardening & Quality: Auto-Quarantine + Gene Divergence + Alert Manager)
```

### Chi Tiết Từng Sprint:

#### 🛡️ SPRINT 0: Nền Tảng An Toàn (Safety Foundation)
1. **Task S0-1**: Tạo `src/mlops/pipeline_state.py` chứa `_atomic_write()`, `load_state()`, `mark_stage()`, `next_pending_stage()`, `is_champion_trade_ready()`, `get_lock()` (sử dụng `filelock`).
2. **Task S0-2**: Cài đặt `is_champion_trade_ready()` gate vào `src/pipeline/model_inference.py::load_best_model()`.

#### ⚡ SPRINT A: Xử Lý Điểm Nghẽn Critical (GAP-1, GAP-2, GAP-3)
1. **Task A1**: Xây dựng `src/mlops/post_promote_hook.py` với 4 stages có khả năng resume khi crash.
2. **Task A2**: Thêm `run_pre_promote_audit()` vào `src/scripts/audit_champion_gene.py` và tích hợp vào `src/quality_gate.py`.
3. **Task A3**: Viết lại `src/scripts/run_post_training.py` theo cơ chế Event-Driven Polling thay cho `sleep()`.
4. **Task A4**: Inject `post_promote_hook` vào `src/mlops/hub_client.py` sau khi promote.

#### 🧪 SPRINT A.5: Integration Test Gate (GAP-12)
1. **Task A5-1**: Viết `tests/test_champion_pipeline_e2e.py` với đầy đủ 4 bài test mô phỏng sandbox. Chạy PASS 100% mới cho phép triển khai tiếp.

#### 📦 SPRINT B: Đồng Bộ Hóa Hệ Thống (GAP-4, GAP-5, GAP-6)
1. **Task B1**: Tạo `src/mlops/packaging_utils.py` với `copy_champion_dir_filtered()`, thay thế toàn bộ `copytree` không an toàn ở `auto_mlops.py` và `hub_client.py`.
2. **Task B2**: Cập nhật `_save_swarm_champion_with_audit()` trong `src/strategy/trainers/base_stream_trainer.py` để trả về `(champion_path, gene_hash)` và kích hoạt hook nền.

#### 🎯 SPRINT C: Tinh Chỉnh & Giám Sát (GAP-7, GAP-8, GAP-13)
1. **Task C1**: Thêm cơ chế `_quarantine_model()` trong `src/pipeline/daily_champion_auditor.py` khi audit FAIL.
2. **Task C2**: Mở rộng `check_gene_level_divergence()` trong `src/scripts/live_backtest_divergence_monitor.py`.
3. **Task C3**: Xây dựng `src/mlops/alert_manager.py` để rate-limit và gom nhóm thông báo Telegram 15 phút.

---

## 📂 5. DANH MỤC FILES TÁC ĐỘNG

| Tệp | Hành động | Sprint | Trách nhiệm chính |
|---|---|---|---|
| `requirements.txt` | Modify | S0 | Thêm `filelock>=3.13.0` |
| `src/mlops/pipeline_state.py` | **NEW** | S0 | Quản lý State Machine, Atomic Write & Lock |
| `src/pipeline/model_inference.py` | Modify | S0 | Khóa an toàn Default-Safe Trade Gate |
| `src/scripts/audit_champion_gene.py` | Modify | A | Thêm hàm `run_pre_promote_audit()` |
| `src/quality_gate.py` | Modify | A | Kiểm toán tiền-thăng hạng |
| `src/mlops/post_promote_hook.py` | **NEW** | A | Điều phối 4 stages hậu thăng hạng |
| `src/scripts/run_post_training.py` | Overwrite | A | Event-driven Hub API polling |
| `src/mlops/hub_client.py` | Modify | A, B | Inject hook và dùng shared packaging utils |
| `tests/test_champion_pipeline_e2e.py` | **NEW** | A.5 | Test suite kiểm tra chu trình khép kín |
| `src/mlops/packaging_utils.py` | **NEW** | B | Lọc payload 50MB và extensions chuẩn |
| `auto_mlops.py` | Modify | B | Xóa `copytree` lỗi, dùng `packaging_utils` |
| `src/strategy/trainers/base_stream_trainer.py` | Modify | B | Trả về tuple và trigger hook nền cục bộ |
| `src/pipeline/daily_champion_auditor.py` | Modify | C | Tự động cách ly model FAIL khỏi trade list |
| `src/scripts/live_backtest_divergence_monitor.py` | Modify | C | Đo lường sai lệch mức Gene |
| `src/mlops/alert_manager.py` | **NEW** | C | Gom cụm và lọc bão thông báo Telegram |

---

## ✅ 6. DEFINITION OF DONE (TIÊU CHUẨN HOÀN THÀNH TỔNG THỂ)

- [ ] `pip install -r requirements.txt` cài đặt thành công `filelock`.
- [ ] `pytest tests/test_champion_pipeline_e2e.py -v` đạt **4/4 PASSED**.
- [ ] Khi kích hoạt 2 hook đồng thời trên cùng 1 Champion, `FileLock` chặn đứng tác vụ thứ 2 (idempotent, 0 double alert).
- [ ] Khi giả lập kill process giữa stage `audit`, chạy lại hook sẽ tiếp tục ngay tại stage `audit` mà không chạy lại `holdout_refresh`.
- [ ] Model mới thăng hạng nhưng chưa hoàn tất pipeline thì `model_inference.py` kiên quyết không nạp vào live trade (Default-Safe).
- [ ] Model bị Audit đánh giá `FAIL` lập tức bị gỡ khỏi `config/trade_champions.json`.
- [ ] `auto_mlops.py` và `hub_client.py` chia sẻ chung bộ lọc `packaging_utils.py`, loại bỏ hoàn toàn nguy cơ rò rỉ file `*.jsonl` lớn lên Cloud.
- [ ] Toàn bộ Backend Unit Tests (`pytest tests/`) vượt qua 100% không suy thoái (Zero Regression).

