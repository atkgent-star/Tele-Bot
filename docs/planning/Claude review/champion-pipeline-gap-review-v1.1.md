# Báo cáo Rà soát Gap v1.1: Nhận Champion → Ra Số Trade
**ABI Council Deep Review Round 2 — 2026-08-26**

---

## Tóm tắt đánh giá bản gốc

Bản gap report gốc map đúng luồng thực tế và định vị chính xác 8 gap theo mức độ. 3 gap CRITICAL (thời gian cứng, thiếu trigger, audit/promote tách rời) đúng là điểm nghẽn lớn nhất — sửa đúng hướng bằng `post_promote_hook.py` và event-driven thay cho `sleep()`.

Council bổ sung 5 vấn đề **kiến trúc bậc cao hơn** mà bản gốc chưa chạm tới: đây là những thứ khiến 3 fix CRITICAL ở trên, dù đúng, vẫn có thể gãy trong vận hành thực tế nếu không xử lý cùng lúc.

---

## I. 5 Gap Bổ Sung (Bậc Kiến Trúc)

### 🔴 GAP-9: Không có State Machine — Pipeline là chuỗi subprocess call rời rạc

**Vấn đề**:
`post_promote_hook.py` như đề xuất trong bản gốc gọi tuần tự 3-4 subprocess (`report_mlops_v2_top10`, `daily_champion_auditor`, inference...). Nếu bước 2 crash sau khi bước 1 đã thành công, hệ thống **không biết mình đang ở đâu**:
- Chạy lại từ đầu → lãng phí, có thể double-alert Telegram.
- Không chạy lại → `holdout_results.json` đã refresh nhưng audit + inference chưa chạy → **dữ liệu tiến bộ dở dang, khó debug**.

**Giải pháp**: Thêm `pipeline_state.json` theo dõi trạng thái từng bước, key theo `champion_version_hash`:

```python
# pipeline_state.py
STAGES = ["holdout_refresh", "audit", "quarantine_check", "inference"]

def load_state(champion_hash: str) -> dict:
    path = f"state/{champion_hash}.json"
    if os.path.exists(path):
        return json.load(open(path))
    return {"champion_hash": champion_hash, "stages": {s: "pending" for s in STAGES}}

def mark_stage(champion_hash: str, stage: str, status: str):
    state = load_state(champion_hash)
    state["stages"][stage] = status
    state["updated_at"] = datetime.utcnow().isoformat()
    _atomic_write(f"state/{champion_hash}.json", state)

def next_pending_stage(champion_hash: str) -> str | None:
    state = load_state(champion_hash)
    for s in STAGES:
        if state["stages"][s] != "done":
            return s
    return None
```

`post_promote_hook.py` sửa lại để **resumable**, không phải chạy-lại-từ-đầu:

```python
def run_post_promote_hook(champion_hash: str):
    while (stage := next_pending_stage(champion_hash)) is not None:
        try:
            _run_stage(stage, champion_hash)
            mark_stage(champion_hash, stage, "done")
        except Exception as e:
            mark_stage(champion_hash, stage, "failed")
            alert_telegram(f"Pipeline stuck tại '{stage}' cho {champion_hash}: {e}")
            break  # dừng, không tự động thử bước sau khi bước hiện tại lỗi
```

**Mức độ**: 🔴 CRITICAL — nếu không có, GAP-2/GAP-3 fix vẫn có thể để lại hệ thống ở trạng thái dở dang mà không ai biết.

---

### 🔴 GAP-10: Không có Idempotency Guard — Trigger trùng lặp

**Vấn đề**: Hub webhook/callback có thể gửi trùng (network retry, at-least-once delivery). Nếu `post_promote_hook` chạy 2 lần song song cho cùng 1 champion:
- Ghi `holdout_results.json` 2 lần cùng lúc → race condition, có thể corrupt file nếu không atomic write.
- `daily_champion_auditor` chạy 2 lần → gửi Telegram alert trùng, lãng phí compute.
- Quarantine logic (GAP-7 fix) có thể toggle qua lại nếu 2 process đọc-sửa-ghi `trade_champions.json` không có lock.

**Giải pháp**: File lock theo `champion_hash`, kết hợp state machine ở GAP-9:

```python
import fcntl  # hoặc filelock package cho cross-platform

def run_post_promote_hook_locked(champion_hash: str):
    lock_path = f"state/{champion_hash}.lock"
    with open(lock_path, "w") as lockfile:
        try:
            fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            logger.info(f"Hook cho {champion_hash} đang chạy ở process khác — bỏ qua")
            return
        run_post_promote_hook(champion_hash)
```

Mọi ghi file trạng thái chia sẻ (`holdout_results.json`, `trade_champions.json`, `pipeline_state.json`) phải dùng **atomic write** (ghi ra file tạm rồi `os.replace()`), để tránh reader đọc phải file dở dang giữa lúc ghi:

```python
def _atomic_write(path: str, data: dict):
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)  # atomic trên cùng filesystem
```

**Mức độ**: 🔴 CRITICAL — đây là nguyên nhân phổ biến nhất của lỗi "ma" (không tái hiện được) trong hệ thống automation nhiều tiến trình.

---

### 🟡 GAP-11: Rollback chỉ xử lý "audit FAIL", chưa xử lý "pipeline crash giữa chừng"

**Vấn đề**: Sprint A (bản gốc) có quarantine khi audit FAIL — đúng. Nhưng nếu **chính post_promote_hook crash** (ví dụ inference module lỗi runtime, không phải audit fail), champion mới đã nằm trong `models_champion/` nhưng chưa qua audit, chưa được xếp hạng — hệ thống ở trạng thái "treo", không rõ có nên trade bằng model này không.

**Giải pháp**: Định nghĩa rõ **default-safe state** — champion mới **mặc định KHÔNG được đưa vào `trade_champions.json` active set** cho tới khi toàn bộ pipeline (bao gồm audit) báo `done`. Kết hợp với state machine GAP-9:

```python
def is_champion_trade_ready(champion_hash: str) -> bool:
    state = load_state(champion_hash)
    return all(s == "done" for s in state["stages"].values())
```

`model_inference.py::load_best_model()` gọi hàm này trước khi load — nếu pipeline chưa hoàn tất, **tiếp tục dùng champion cũ đã trade-ready gần nhất**, không phải model mới chưa qua kiểm định đầy đủ.

**Mức độ**: 🟡 HIGH — đóng nốt lỗ hổng còn sót lại của GAP-3/GAP-7.

---

### 🟡 GAP-12: Chưa có Integration Test cho toàn chuỗi trước khi đụng Production

**Vấn đề**: Cả Sprint A, B, C trong bản gốc đều sửa trực tiếp trên pipeline production-critical (promote → audit → inference → trade). Không có bước validate chuỗi nối end-to-end bằng dữ liệu giả lập trước khi để chạy thật.

**Giải pháp**: Thêm 1 test harness dùng model giả (`synthetic_champion_fixture`) chạy qua toàn bộ `post_promote_hook` trong môi trường sandbox, xác nhận:
- State machine chuyển đúng thứ tự `pending → done` qua từng stage.
- Atomic write không để lại file `.tmp` mồ côi khi crash giữa chừng (test bằng cách kill process ở giữa 1 stage).
- Idempotency: gọi hook 2 lần liên tiếp cho cùng `champion_hash` → lần 2 phải no-op, không double-alert.

**Mức độ**: 🟡 HIGH — bắt buộc chạy PASS trước khi merge Sprint A vào production.

---

### 🟢 GAP-13: Alert Fatigue — Chưa có Rate-limit/Group cho Telegram

**Vấn đề**: Sau khi thêm audit pre-promote (Sprint A), auto-quarantine (Sprint C), state machine failure alert (GAP-9), circuit breaker (đã đề xuất ở plan Match2/Allocator trước), số lượng alert Telegram tăng đáng kể. Rủi ro: alert quan trọng bị chìm giữa alert thường quy.

**Giải pháp**: Gom alert theo `champion_hash` + `stage` trong cửa sổ 15 phút, chỉ gửi 1 tin tổng hợp thay vì spam từng lỗi riêng lẻ. Phân loại severity rõ trong tin nhắn (🔴 CRITICAL cần xem ngay / 🟡 cần xem trong ngày).

**Mức độ**: 🟢 MEDIUM.

---

## II. Liên Kết Với Bản Review Trước (Match2 / A_Allocator v1.4)

GAP-8 (`reality_gap_evaluator.py` chưa xây) **không nên xây riêng** — nó trùng phạm vi với **§6 Giám Sát Phân Kỳ Live-vs-Backtest** đã spec trong bản review Match2/A_Allocator trước đó (`check_live_backtest_divergence()`), vốn cũng dùng chính `live_backtest_divergence_monitor.py` mà GAP-8 nhắc tới.

**Đề xuất hợp nhất**:
- `reality_gap_evaluator.py` = lớp mở rộng của `check_live_backtest_divergence()`, thêm so sánh ở **mức gene** (không chỉ Sharpe tổng) giữa ML Train và Sandbox Live 90 ngày.
- Dùng chung `deflated_sharpe_ratio()` (đã spec ở §5 bản trước) làm tiêu chí phụ: nếu DSR của Champion thấp NHƯNG live 90 ngày vẫn khớp kỳ vọng, đó là tín hiệu đáng xem lại ngưỡng DSR; nếu DSR cao nhưng live lệch mạnh, xác nhận nghi ngờ overfit là đúng.
- Tránh 2 module độc lập cùng đọc `holdout_results.json` và tính lại Sharpe theo 2 công thức khác nhau — nguồn sai lệch dễ phát sinh y hệt GAP-4.

---

## III. Bảng Tổng Hợp v1.1 (11 gap)

| # | Gap | Mức độ | Ghi chú |
|---|-----|--------|---------|
| 1 | Thời gian cứng 12:46 | 🔴 CRITICAL | Giữ fix bản gốc (event-driven) |
| 2 | Thiếu trigger sau promote | 🔴 CRITICAL | Giữ fix bản gốc (`post_promote_hook`), nay resumable theo GAP-9 |
| 3 | Audit/Promote tách rời | 🔴 CRITICAL | Giữ fix bản gốc, đóng nốt bởi GAP-11 |
| **9** | **Không có state machine** | 🔴 CRITICAL | **Mới — nền tảng cho fix 1-3 hoạt động an toàn** |
| **10** | **Thiếu idempotency guard** | 🔴 CRITICAL | **Mới — chặn race condition/trigger trùng** |
| 4 | holdout_results.json stale | 🟡 HIGH | Giữ fix bản gốc, dùng atomic write (GAP-10) |
| 5 | auto_mlops.py copytree không lọc | 🟡 HIGH | Giữ fix bản gốc, nên rút thành shared util dùng chung với `hub_client.py` |
| 6 | Local Train thiếu post-train hook | 🟡 HIGH | Giữ fix bản gốc |
| **11** | **Rollback chưa xử lý pipeline crash** | 🟡 HIGH | **Mới — default-safe state cho `load_best_model()`** |
| **12** | **Thiếu integration test end-to-end** | 🟡 HIGH | **Mới — gate bắt buộc trước khi merge Sprint A** |
| 7 | Audit FAIL không auto-quarantine | 🟢 MEDIUM | Giữ fix bản gốc |
| 8 | Reality Gap Evaluator chưa xây | 🟢 MEDIUM | Hợp nhất với §6 bản Match2/Allocator, không xây riêng |
| **13** | **Alert fatigue** | 🟢 MEDIUM | **Mới** |

---

## IV. Lộ Trình Triển Khai Đã Sắp Lại Thứ Tự

### Sprint 0 (mới — làm trước tất cả) — Nền Tảng An Toàn
- [ ] `pipeline_state.json` + `_atomic_write()` (GAP-9)
- [ ] File lock theo `champion_hash` (GAP-10)
- [ ] `is_champion_trade_ready()` gate trong `model_inference.py` (GAP-11)

> **Lý do đặt trước Sprint A**: Nếu build `post_promote_hook.py` (Sprint A gốc) trước khi có state machine + lock, chính hook đó sẽ là nguồn race condition mới. Làm nền trước, gắn logic nghiệp vụ sau.

### Sprint A — Fix Critical Gaps (1-3), viết trên nền Sprint 0
- Giữ nguyên A1-A3 như bản gốc, nhưng `post_promote_hook.py` gọi qua `run_post_promote_hook_locked()`.

### Sprint A.5 (mới, bắt buộc trước khi merge Sprint A) — Integration Test
- [ ] Test harness `synthetic_champion_fixture` (GAP-12) chạy PASS trong sandbox.

### Sprint B — Fix High Gaps (4-6)
- Giữ nguyên B1-B2 bản gốc. B1 nên refactor thành `src/mlops/packaging_utils.py` dùng chung cho cả `auto_mlops.py` và `hub_client.py` để bug lọc extension không tái phát ở module thứ 3 sau này.

### Sprint C — Medium Gaps (7, 8, 13)
- C1 (auto-quarantine) giữ nguyên.
- C2: đổi tên/scope thành mở rộng `live_backtest_divergence_monitor.py` thay vì module `reality_gap_evaluator.py` riêng biệt (mục II).
- C3 (mới): Alert grouping/rate-limit (GAP-13).

---

## V. Next Steps

1. Sprint 0 trước tiên — không có ngoại lệ, kể cả khi áp lực deploy Sprint A gấp.
2. Viết Sprint A.5 integration test song song với Sprint A code, không phải sau khi code xong.
3. Khi merge Sprint B, xoá code lọc extension trùng lặp trong `hub_client.py` và `auto_mlops.py`, thay bằng `packaging_utils.py` chung.
4. Trước khi build GAP-8/C2, đọc lại §5-§6 bản Match2/A_Allocator v1.4 để tránh 2 nguồn tính Sharpe khác công thức.
