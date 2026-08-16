# EPIC 12 (Phase F): Vanguard Architecture — Bản Hoàn Thiện
*Hội đồng chuyên gia: System Architect · ML Engineer · MLOps · Quant Risk*
*Đánh giá tài liệu gốc: EPIC 12 Vanguard Architecture & Guardrails*
*Version: 2.0 — Refined | Status: Ready for execution*

---

## Mục lục

1. [Verdict hội đồng](#1-verdict-hội-đồng)
2. [Vấn Top 1 — Thứ tự Sprint gây retrain lãng phí (Blocking chiến lược)](#2-vấn-Top-1)
3. [Vấn Top 2 — Xóa model cũ trước khi có model mới (Blocking vận hành)](#3-vấn-Top-2)
4. [Vấn Top 3 — OOF Stacking chưa được nêu rõ trong Sprint 36](#4-vấn-Top-3)
5. [Vấn Top 4 — Circuit Breaker không có cơ chế reset](#5-vấn-Top-4)
6. [Vấn Top 5 — Rename "M4→A" nguy hiểm nếu search/replace ngây thơ](#6-vấn-Top-5)
7. [Vấn Top 6 — Regex grading_engine phá vỡ dữ liệu lịch sử](#7-vấn-Top-6)
8. [Vấn Top 7 — B1 output lưu ở đâu chưa nhất quán](#8-vấn-Top-7)
9. [Lộ trình Sprint đã sửa (v2.0)](#9-lộ-trình-sprint-v20)
10. [Definition of Done cho từng Sprint](#10-definition-of-done)
11. [Checklist Doc Ops đã sửa](#11-checklist-doc-ops)

---

## 1. Verdict hội đồng

Plan gốc có Blast Radius Analysis rất tốt — phân vùng Đỏ/Vàng/Xanh/An toàn là cách tiếp cận đúng chuẩn cho một cuộc tái cấu trúc lớn. Tuy nhiên có **2 vấn đề blocking** cần sửa trước khi bắt đầu Sprint 36, và **5 vấn đề quan trọng** cần vá trong quá trình thực hiện 4 sprint con.

| # | Vấn Top | Mức độ |
|---|---|---|
| 1 | Thứ tự Sprint khiến A phải retrain 2-3 lần, chạy production với raw proba trong 3 sprint | Blocking chiến lược |
| 2 | Xóa `.pkl` cũ trước khi có model mới — mất Allocator hoàn toàn nếu build fail | Blocking vận hành |
| 3 | OOF Stacking không được nêu rõ trong bước xây A — nguy cơ lặp lại đúng loại lỗi vừa sửa | Quan trọng |
| 4 | Circuit Breaker không có tiêu chí reset — 1 false positive = ngừng trading vĩnh viễn | Quan trọng |
| 5 | "M4 → A" là search/replace nguy hiểm nếu làm ngây thơ (ký tự đơn) | Quan trọng |
| 6 | Regex grading_engine đổi hoàn toàn sang tên mới — dữ liệu M4 cũ trong DB mất khả năng truy vấn | Quan trọng |
| 7 | B1 lưu regime vào "Redis cache hoặc file JSON" — chọn cả hai gây thiếu nhất quán | Cần làm rõ |

---

## 2. Vấn Top 1 — Thứ tự Sprint gây retrain lãng phí (Blocking chiến lược)

### Phân tích

Thứ tự hiện tại: **Sprint 36 (xây A) → Sprint 37 (B1) → Sprint 38 (B2) → Sprint 39 (B3)**.

Chính tài liệu gốc nêu lý do xây B2: *"Khi A dùng raw probabilities để tính Kelly sizing → Over-allocation"*. Nhưng Sprint 36 xây A xong sẽ đưa vào production ngay, và A sẽ **tiếp tục dùng raw probabilities** cho đến hết Sprint 38 — tức là vấn đề Over-allocation mà B2 sinh ra để giải quyết vẫn tồn tại nguyên vẹn suốt gần 3 sprint. Tương tự, `regime_multiplier` (nêu là thiếu sót của A cũ) cũng không được đưa vào cho đến Sprint 37 xong.

Hệ quả: A sẽ phải được **retrain ít nhất 2 lần** — lần 1 ở Sprint 36 (raw features), lần 2 sau khi có B1+B2 để tích hợp regime + calibrated proba. Retrain 2 lần tốn công, và giai đoạn giữa (Sprint 36→38) production chạy với đúng loại rủi ro mà cả epic này được sinh ra để giải quyết.

### Giải pháp — Không đảo thứ tự Sprint, nhưng tách A thành 2 giai đoạn rõ ràng

Không cần đảo ngược toàn bộ roadmap (áp lực fix lỗ PnL đang chảy máu là có thật, cần dừng ngay). Thay vào đó:

**Sprint 36 → đổi tên thành "Sprint 36: Emergency Patch — A v1 (Interim)"**
- Mục tiêu duy nhất: dừng chảy máu do KFold leakage. KHÔNG coi đây là kiến trúc cuối cùng.
- Đánh dấu rõ trong code: `# A_VERSION = "v1_interim_no_regime_no_calibration"`
- Deploy với cảnh báo rõ trong log mỗi lần chạy: `"[A] Running v1 INTERIM — chưa có regime/calibration, sẽ retrain ở Sprint 38.5"`

**Thêm Sprint mới — "Sprint 38.5: A v2 Final Retrain"** (chèn giữa Sprint 38 và 39)
- Retrain A với đầy đủ input từ B1 (regime) và B2 (calibrated probabilities).
- Đây mới là kiến trúc "final" — Sprint 36 chỉ là bản vá khẩn cấp.
- So sánh A v1 vs A v2 trên cùng OOS holdout để định lượng cải thiện thực tế.

```python
# Checklist code-level đánh dấu version, thêm vào a_allocator.py
A_VERSION = "v1_interim"  # Sprint 36
# A_VERSION = "v2_final"  # Sprint 38.5 — sau khi có B1+B2

def get_a_version_warning() -> str:
    if A_VERSION == "v1_interim":
        return (
            "[A WARNING] Đang chạy phiên bản v1_interim — "
            "KHÔNG có regime-awareness, KHÔNG có calibrated probability. "
            "Kelly sizing có thể bị Over-allocation. "
            "Retrain v2_final sẽ diễn ra ở Sprint 38.5."
        )
    return ""
```

**DoD Vấn Top 1:**
- [ ] Sprint 36 được đổi tên phản ánh đúng bản chất "Emergency Patch — Interim"
- [ ] `A_VERSION` constant tồn tại trong `a_allocator.py`, log warning mỗi lần chạy nếu là interim
- [ ] Sprint 38.5 được thêm vào roadmap với DoD riêng (xem Section 9)
- [ ] Báo cáo so sánh A v1 vs A v2 trên cùng holdout period được yêu cầu trước khi archive A v1

---

## 3. Vấn Top 2 — Xóa model cũ trước khi có model mới (Blocking vận hành)

### Phân tích

Bước 2 của Sprint 36: *"Xóa `cache/models/m4_meta_evolution.pkl`"* — thực hiện **trước** khi `a_allocator.py` được viết và train thành công (bước 3-4). Nếu `a_allocator.py` build lỗi hoặc quality gate không đạt, hệ thống production sẽ **hoàn toàn không có Allocator nào** — không phải "Allocator lỗi" (như hiện tại) mà là "không có Allocator" (tệ hơn).

### Giải pháp — Archive, không xóa

```bash
# Thay bước 2 bằng lệnh này — archive thay vì xóa
mkdir -p cache/models/archive
mv cache/models/m4_meta_evolution.pkl \
   cache/models/archive/m4_meta_evolution_$(date +%Y%m%d_%H%M%S).pkl.deprecated
```

**Thứ tự đúng của Sprint 36:**
```
1. Backup toàn bộ dự án (có timestamp)
2. Archive m4_meta_evolution.pkl (KHÔNG xóa)
3. Tạo a_allocator.py, train, validate quality gate
4. CHỈ SAU KHI A v1 pass quality gate → mới refactor các file gọi đến A
5. Deploy A v1, giữ archive của M4 cũ tối thiểu 30 ngày để rollback nếu cần
```

**DoD Vấn Top 2:**
- [ ] File cũ được archive với timestamp, không bị xóa vĩnh viễn
- [ ] Refactor các file gọi (`ml_inference_runner.py` v.v.) chỉ thực hiện SAU KHI A v1 pass quality gate
- [ ] Có script rollback: `scripts/rollback_to_m4.sh` phục hồi từ archive nếu A v1 gặp sự cố nghiêm trọng trong 7 ngày đầu

---

## 4. Vấn Top 3 — OOF Stacking chưa được nêu rõ trong Sprint 36

### Phân tích

Tài liệu tham chiếu `sprint-20-expert-review.md` (Mục 8) về "OOF Stacking chuẩn", nhưng bước 3 của Sprint 36 chỉ ghi: *"Tạo `a_allocator.py` với `XGBClassifier(max_depth=3)` + `TimeSeriesSplit(n_splits=5)`"*. Điều này **chưa đủ cụ thể** — `TimeSeriesSplit` có thể chỉ được dùng để tune hyperparameter của A, chứ không đảm bảo rằng **features đầu vào của A (predictions từ M1/M2/M3)** được tạo theo Out-of-Fold.

Đây là điểm mấu chốt: nếu M1/M2/M3 predictions dùng để train A là in-sample (mô hình đã "thấy" data đó khi train chính nó), A sẽ học được thông tin rò rỉ y hệt bản chất lỗi KFold leakage vừa sửa — chỉ khác cơ chế, không khác hậu quả.

### Giải pháp — Bổ sung yêu cầu OOF tường minh vào bước 3

```python
# src/strategy/a_allocator.py — bổ sung bắt buộc

from sklearn.model_selection import TimeSeriesSplit
from xgboost import XGBClassifier
import numpy as np

def build_oof_meta_features(m1_model, m2_model, m3_model,
                             X_train, y_train, n_splits: int = 5) -> np.ndarray:
    """
    BẮT BUỘC: Features đầu vào cho A phải là Out-of-Fold predictions
    của M1/M2/M3, KHÔNG phải in-sample predictions.
    Đây là điểm khác biệt sống còn giữa A đúng và A tái lặp lỗi cũ.
    """
    tscv = TimeSeriesSplit(n_splits=n_splits)
    meta_features = np.zeros((len(X_train), 3))  # 3 cột: m1, m2, m3 proba

    for train_idx, val_idx in tscv.split(X_train):
        m1_fold = m1_model.clone().fit(X_train.iloc[train_idx])
        m2_fold = m2_model.clone().fit(X_train.iloc[train_idx])
        m3_fold = m3_model.clone().fit(X_train.iloc[train_idx])

        meta_features[val_idx, 0] = m1_fold.predict_proba(X_train.iloc[val_idx])[:, 1]
        meta_features[val_idx, 1] = m2_fold.predict_proba(X_train.iloc[val_idx])[:, 1]
        meta_features[val_idx, 2] = m3_fold.predict_proba(X_train.iloc[val_idx])[:, 1]

    return meta_features  # Dùng cái này để train A, KHÔNG dùng in-sample predictions


def train_a_allocator(X_train, y_train):
    meta_X = build_oof_meta_features(m1, m2, m3, X_train, y_train)
    a_model = XGBClassifier(max_depth=3, n_estimators=200,
                             eval_metric="auc", random_state=42)
    a_model.fit(meta_X, y_train)
    return a_model
```

**DoD Vấn Top 3:**
- [ ] `build_oof_meta_features()` tồn tại và được gọi trước `a_model.fit()`
- [ ] Test: features dùng để train A KHÔNG được tạo từ M1/M2/M3 đã fit trên toàn bộ tập train
- [ ] Bổ sung dòng này vào bước 3 của Sprint 36 trong roadmap chính thức

---

## 5. Vấn Top 4 — Circuit Breaker không có cơ chế reset

### Phân tích

Sprint 39 bước 2: *"khi `is_tripped=True` → ghi flag → `ml_inference_runner.py` đọc flag, nếu True thì abort toàn bộ pipeline"*. Không có mô tả nào về **khi nào và bằng cách nào** flag này được đặt lại `False`. Nếu không có cơ chế reset rõ ràng, một lần dương tính giả (false positive) từ KL Divergence sẽ khiến hệ thống **ngừng trading vĩnh viễn** cho đến khi ai đó phát hiện và sửa tay.

### Giải pháp — Recovery Criteria tường minh + Shadow Mode trước khi live

```python
# src/strategy/b3_circuit_breaker.py — bổ sung

import json
from pathlib import Path
from datetime import datetime, timedelta

STATE_PATH = Path("cache/system_state.json")

RECOVERY_CONSECUTIVE_NORMAL_DAYS = 3   # Cần 3 ngày liên tiếp KL bình thường để auto-reset
MAX_AUTO_TRIP_DURATION_DAYS = 14       # Sau 14 ngày trip mà chưa tự reset → cần người can thiệp


def check_and_update_breaker_state(kl_divergence: float, threshold: float) -> dict:
    state = _load_state()
    today = datetime.now().date().isoformat()

    if kl_divergence > threshold:
        state["is_tripped"] = True
        state["tripped_at"] = state.get("tripped_at") or today
        state["consecutive_normal_days"] = 0
        _send_telegram(
            f"🔴 [B3] Circuit Breaker TRIPPED — KL={kl_divergence:.4f} > {threshold}. "
            f"Pipeline bị chặn từ {today}."
        )
    else:
        if state.get("is_tripped"):
            state["consecutive_normal_days"] = state.get("consecutive_normal_days", 0) + 1
            if state["consecutive_normal_days"] >= RECOVERY_CONSECUTIVE_NORMAL_DAYS:
                state["is_tripped"] = False
                state["tripped_at"] = None
                _send_telegram(
                    f"🟢 [B3] Circuit Breaker AUTO-RESET sau "
                    f"{RECOVERY_CONSECUTIVE_NORMAL_DAYS} ngày KL bình thường."
                )

    # Cảnh báo nếu trip quá lâu mà không tự reset — cần người can thiệp
    if state.get("is_tripped") and state.get("tripped_at"):
        tripped_days = (datetime.now().date() -
                        datetime.fromisoformat(state["tripped_at"]).date()).days
        if tripped_days >= MAX_AUTO_TRIP_DURATION_DAYS:
            _send_telegram(
                f"⚠️ [B3] Circuit Breaker đã trip {tripped_days} ngày liên tục "
                f"KHÔNG tự reset được. CẦN NGƯỜI KIỂM TRA THỦ CÔNG."
            )

    _save_state(state)
    return state


def manual_reset(reason: str, approved_by: str):
    """Cho phép reset thủ công qua lệnh admin, có audit log."""
    state = _load_state()
    state["is_tripped"] = False
    state["tripped_at"] = None
    state["consecutive_normal_days"] = 0
    _save_state(state)
    _log_audit(f"MANUAL RESET by {approved_by}: {reason}")


def _load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"is_tripped": False}

def _save_state(state: dict):
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False))
```

**Bổ sung Shadow Mode cho Sprint 39 bước 2:** Trước khi cho phép `is_tripped=True` thực sự abort pipeline, chạy 7 ngày ở chế độ **chỉ log**, không chặn, để xác nhận ngưỡng KL Divergence không gây false positive quá thường xuyên trên data thực tế hiện tại.

**DoD Vấn Top 4:**
- [ ] `check_and_update_breaker_state()` có logic auto-reset sau N ngày bình thường liên tiếp
- [ ] Cảnh báo Telegram riêng khi trip kéo dài bất thường (>14 ngày) cần người can thiệp
- [ ] `manual_reset()` có audit log
- [ ] Chạy Shadow Mode 7 ngày trước khi kích hoạt hard-stop thật

---

## 6. Vấn Top 5 — Rename "M4 → A" nguy hiểm nếu search/replace ngây thơ

### Phân tích

Bảng Danh Pháp Mới viết đơn giản "M4 → A". Nếu ai đó (người hoặc AI Agent) thực hiện `sed -i 's/M4/A/g'` hoặc tương tự trên toàn bộ codebase/docs, hậu quả sẽ nghiêm trọng: mọi biến, comment, docstring có chữ "M4" (kể cả không liên quan, ví dụ "M4 rifle" trong một comment ẩn dụ nào đó, hoặc tên biến `m4x` bất kỳ) sẽ bị phá hỏng.

### Giải pháp — Guardrail tường minh trong Doc Ops

```
QUY TẮC BẮT BUỘC khi rename M4 → A:
1. KHÔNG BAO GIỜ search/replace với pattern trần "M4" hoặc "A" đơn lẻ.
2. CHỈ dùng các compound identifier cụ thể đã liệt kê trong bảng Vùng Vàng/Xanh:
   - "m4_meta_evolution" → "a_allocator"
   - "M4MetaLearner"      → "AllocatorWidget"
   - "run_m4_meta_evolution" → "run_allocator"
   - "getM4Status"        → "getAllocatorStatus"
   - "/m4/status"         → "/allocator/status"
   - "defenses.m4"        → "defenses.a"  (chỉ trong JSON key path cụ thể)
3. Với văn bản mô tả (docs), dùng cụm từ đầy đủ: "Module A (Allocator)"
   thay vì chỉ viết "A" đơn lẻ, để tránh nhầm với mạo từ tiếng Anh trong câu.
4. Sau khi rename xong MỖI FILE, chạy: grep -rn "\bM4\b" <file>
   để xác nhận không còn sót tham chiếu cũ (không dùng cho bulk-replace,
   chỉ dùng để KIỂM TRA sau khi sửa tay từng chỗ).
```

**DoD Vấn Top 5:**
- [ ] Guardrail trên được thêm vào đầu Section 6 (Doc Ops) của roadmap
- [ ] Mỗi file trong bảng Vùng Vàng/Xanh được sửa thủ công theo compound identifier, không bulk search/replace
- [ ] `grep -rn "\bM4\b"` chạy sau cùng để xác nhận sạch sót

---

## 7. Vấn Top 6 — Regex grading_engine phá vỡ dữ liệu lịch sử

### Phân tích

Bước trong Vùng Vàng: *"Đổi string `m4_meta` trong regex → `a_allocator`"*. Nhưng Section An Toàn ghi rõ: *"Database schema chỉ thêm model_name mới, không xóa record cũ"* — nghĩa là DB vẫn còn các record cũ có `model_name = "m4_meta"`. Nếu regex trong `grading_engine.py` **chỉ** match `a_allocator` mà không còn match `m4_meta`, mọi truy vấn/report/backtest liên quan đến dữ liệu M4 lịch sử sẽ **im lặng biến mất** khỏi kết quả — không lỗi, không cảnh báo, chỉ là thiếu dữ liệu mà không ai để ý.

### Giải pháp — Regex tương thích ngược

```python
# src/strategy/grading_engine.py (L145) — SỬA THÀNH

# SAI — chỉ match tên mới, làm mất dữ liệu M4 lịch sử
# pattern = r"a_allocator"

# ĐÚNG — match cả tên cũ và mới, gắn nhãn version để phân biệt khi cần
ALLOCATOR_MODEL_PATTERN = r"(?:m4_meta(?:_evolution)?|a_allocator)"

def normalize_allocator_name(model_name: str) -> str:
    """
    Chuẩn hóa tên hiển thị trong report — luôn hiện 'A (Allocator)'
    dù dữ liệu gốc trong DB là tên cũ hay mới.
    """
    import re
    if re.match(r"m4_meta", model_name):
        return "A (Allocator) [legacy-M4]"
    return "A (Allocator)"
```

**DoD Vấn Top 6:**
- [ ] Regex mới match cả `m4_meta*` và `a_allocator`
- [ ] Test: query lịch sử với record `model_name="m4_meta_evolution"` vẫn trả về đúng trong report mới
- [ ] `normalize_allocator_name()` gắn nhãn `[legacy-M4]` để phân biệt khi debug nhưng không làm mất dữ liệu

---

## 8. Vấn Top 7 — B1 output lưu ở đâu chưa nhất quán

### Phân tích

Sprint 37 bước 3 ghi: *"Lưu output `regime` vào Redis cache **hoặc** file JSON"* — chữ "hoặc" cho thấy quyết định chưa chốt. Nếu B1 ghi vào Redis nhưng A đọc từ JSON (hoặc ngược lại do 2 người implement khác thời điểm), hệ thống sẽ đọc regime cũ/mặc định mà không có lỗi rõ ràng.

### Giải pháp — Chốt một nguồn duy nhất, tái dùng file state đã có

Hệ thống đã có `cache/system_state.json` dùng cho B3 (Vấn Top 4). Top xuất **gộp chung** — dùng một file trạng thái hệ thống duy nhất cho cả regime và circuit breaker, giảm số lượng moving parts:

```python
# cache/system_state.json — schema thống nhất
{
    "regime": {
        "current": "ranging",
        "updated_at": "2026-06-30T18:35:00",
        "confidence": 0.82
    },
    "circuit_breaker": {
        "is_tripped": false,
        "tripped_at": null,
        "consecutive_normal_days": 0
    }
}
```

```python
# src/strategy/b1_regime_radar.py — ghi vào cùng file với B3
def save_regime_to_state(regime: str, confidence: float):
    state = _load_state()  # dùng chung hàm load/save với b3_circuit_breaker.py
    state["regime"] = {
        "current": regime,
        "updated_at": datetime.now().isoformat(),
        "confidence": confidence,
    }
    _save_state(state)
```

**Lý do chọn file JSON thay vì Redis:** Hệ thống đã dùng Redis cho các mục đích khác (Consumer Groups, debounce locks theo ghi chú trước đó) — nhưng cho một giá trị đơn giản, cập nhật 1 lần/ngày (regime) và ít khi cập nhật (circuit breaker), thêm dependency Redis vào đường inference chính làm tăng điểm lỗi mà không có lợi ích tương xứng. File JSON local đơn giản, dễ debug (đọc bằng mắt), và nhất quán với pattern `m6_prewarm_state.pkl` đã dùng trước đó trong hệ thống.

**DoD Vấn Top 7:**
- [ ] Sửa Sprint 37 bước 3: chốt dùng `cache/system_state.json`, xóa từ "hoặc Redis"
- [ ] B1 và B3 dùng chung hàm `_load_state()` / `_save_state()` (tạo trong file dùng chung `src/strategy/system_state.py`)
- [ ] A đọc `state["regime"]["current"]` khi inference — test xác nhận A nhận đúng giá trị B1 vừa ghi

---

## 9. Lộ trình Sprint đã sửa (v2.0)

```
Sprint 36 — Emergency Patch: A v1 (Interim)
├── Backup có timestamp
├── Archive (KHÔNG xóa) m4_meta_evolution.pkl
├── Xây a_allocator.py với OOF meta-features (Vấn Top 3) bắt buộc
├── A_VERSION = "v1_interim" — log warning mỗi lần chạy
├── Refactor code CHỈ SAU KHI A v1 pass quality gate
└── DoD: xem Section 10.1

Sprint 37 — B1 Regime Radar (Entropy → HMM)
├── Tách class, nâng cấp HMM + BIC selection
├── Ghi kết quả vào cache/system_state.json (Vấn Top 7 — chốt 1 nguồn)
└── DoD: xem Section 10.2

Sprint 38 — B2 Calibrator
├── Walk-Forward Calibration (Isotonic/Platt theo cửa sổ 30 ngày)
├── Hook vào pipeline: M1/M2/M3 → B2 → A
└── DoD: xem Section 10.3

Sprint 38.5 — A v2 Final Retrain  [MỚI THÊM]
├── Retrain A với input đã có regime (B1) + calibrated proba (B2)
├── So sánh A v1 vs A v2 trên cùng OOS holdout
├── A_VERSION = "v2_final"
└── DoD: xem Section 10.4

Sprint 39 — B3 Circuit Breaker (Productionize)
├── Đổi tên class, thêm Isolation Forest
├── Recovery criteria + Shadow Mode 7 ngày (Vấn Top 4) BẮT BUỘC trước khi live
├── manual_reset() với audit log
└── DoD: xem Section 10.5
```

---

## 10. Definition of Done cho từng Sprint

### 10.1 — Sprint 36 (A v1 Interim)
- [ ] `m4_meta_evolution.pkl` được archive với timestamp, không bị xóa
- [ ] `a_allocator.py` dùng `build_oof_meta_features()` — không dùng in-sample predictions
- [ ] `A_VERSION = "v1_interim"` xuất hiện và log warning mỗi lần chạy
- [ ] Quality gate: AUC trên OOS holdout ≥ 0.52 trước khi refactor các file gọi
- [ ] `scripts/rollback_to_m4.sh` tồn tại và test chạy được
- [ ] Tất cả rename dùng compound identifier, không bulk search/replace (Vấn Top 5)
- [ ] Regex `grading_engine.py` tương thích ngược với `m4_meta*` (Vấn Top 6)

### 10.2 — Sprint 37 (B1 Regime Radar)
- [ ] HMM với BIC selection tự chọn số trạng thái, không hardcode = 3
- [ ] Regime ghi vào `cache/system_state.json`, dùng chung schema với B3
- [ ] `nightly_maintenance.py` gọi B1 và verify file state được cập nhật đúng ngày

### 10.3 — Sprint 38 (B2 Calibrator)
- [ ] Walk-Forward Calibration chạy trên cửa sổ 30 ngày, không calibrate 1 lần cho toàn bộ lịch sử
- [ ] Tái sử dụng logic Platt Scaling đã có ở `inference_m3_top.py` (L287-291) làm tham chiếu, không viết lại từ đầu
- [ ] Test: Brier Score sau calibration thấp hơn trước calibration trên cùng validation set

### 10.4 — Sprint 38.5 (A v2 Final Retrain) — MỚI
- [ ] A v2 nhận đủ 2 input mới: `regime` (từ B1) và calibrated probabilities (từ B2)
- [ ] Báo cáo so sánh A v1 vs A v2: AUC, PnL, Max Drawdown trên cùng OOS holdout
- [ ] `A_VERSION` đổi thành `"v2_final"` chỉ sau khi A v2 vượt A v1 trên ít nhất 2/3 metrics
- [ ] Archive A v1 giống cách đã archive M4 cũ (không xóa)

### 10.5 — Sprint 39 (B3 Circuit Breaker)
- [ ] Shadow Mode chạy tối thiểu 7 ngày trước khi bật hard-stop thật
- [ ] Auto-reset sau `RECOVERY_CONSECUTIVE_NORMAL_DAYS` ngày bình thường liên tiếp
- [ ] Cảnh báo riêng khi trip kéo dài bất thường (>14 ngày)
- [ ] `manual_reset()` có audit log ghi rõ người duyệt và lý do
- [ ] Isolation Forest bổ sung, không thay thế hoàn toàn KL Divergence (dùng song song)

---

## 11. Checklist Doc Ops đã sửa

```
□ docs/planning/checklist.md: Append EPIC 12 tasks — bao gồm Sprint 38.5 mới
□ docs/architecture/system-design.md: Vẽ lại Mermaid diagram, thêm rõ luồng
    B1/B2 → A (không phải A độc lập rồi B1/B2 gắn thêm)
□ docs/stories/multi-stream-architecture.md: SỬA TAY từng compound identifier
    theo bảng ở Vấn Top 5 — TUYỆT ĐỐI KHÔNG bulk search/replace "M4"/"A" trần
□ docs/planning/prd.md: Cập nhật Glossary — thêm chú thích A có 2 version
    (v1_interim Sprint 36, v2_final Sprint 38.5)
□ Xóa docs/stories/sprint-36-m4-refactor-plan.md CHỈ SAU KHI Sprint 36 DoD
    hoàn tất và archive backup, không xóa ngay khi bắt đầu
□ MỚI: docs/planning/rollback-procedures.md — ghi rõ cách rollback về M4 cũ
    nếu A v1/v2 gặp sự cố nghiêm trọng trong 30 ngày đầu
```

---

*Bản hoàn thiện được xây dựng bởi Hội đồng chuyên gia AI dựa trên EPIC 12 gốc*
*Version: 2.0 | Phase F | Liên kết: sprint-20-full-review-v2.1.md · sprint-20-master-plan-review.md*
