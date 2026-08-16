# Sprint 47: Vanguard Integrity — Bản Hoàn Thiện
*Hội đồng chuyên gia: ML Engineer · AI Engineer · Data Engineer*
*Đánh giá: Sprint 47 gốc (Vanguard Integrity Sprint)*
*Version: 2.0 — Final polish trước khi thực thi*

---

## Verdict hội đồng

Sprint 47 xác định đúng 6 Gap kiến trúc thực sự tồn tại, và cách tiếp cận theo 3 tầng (Hotfix → Critical → CIO Dynamic → Monitoring) là hợp lý. Tuy nhiên có **2 vấn đề nghiêm trọng** cần sửa trước khi thực thi — một trong số đó là **tái tạo chính xác một bug đã được vá ở review trước** — và **4 điểm cần bổ sung** để tránh lỗ hổng ẩn.

| # | Vấn đề | Mức độ |
|---|---|---|
| 1 | S47-1 tái tạo bug index misalignment (đã vá ở Outer OOS eval trước đó) | **Blocking** |
| 2 | S47-3 mâu thuẫn nội bộ: 2 nguồn đọc P_abs khác nhau trong cùng tài liệu | **Blocking** |
| 3 | Sau S47-1, cần retrain toàn bộ stream — chưa là gate bắt buộc | Quan trọng |
| 4 | P_abs fallback khi `oos_probs` rỗng đang đảo ngược logic an toàn | Quan trọng |
| 5 | Thuật toán cốt lõi của S47-4 (CIO Advisor) chỉ là 1 dòng comment | Quan trọng |
| 6 | `daily_penalty` bị xóa khỏi Optuna search space nhưng có thể còn dangling reference trong công thức penalty | Cần verify |

---

## Mục lục

1. [Vấn đề 1 — S47-1 tái tạo bug index misalignment](#1-vấn-đề-1)
2. [Vấn đề 2 — S47-3 mâu thuẫn về nguồn đọc P_abs](#2-vấn-đề-2)
3. [Vấn đề 3 — Retrain gate sau S47-1](#3-vấn-đề-3)
4. [Vấn đề 4 — P_abs fallback đảo ngược logic an toàn](#4-vấn-đề-4)
5. [Vấn đề 5 — Thuật toán CIO Advisor cần code-ready](#5-vấn-đề-5)
6. [Vấn đề 6 — Verify daily_penalty không để lại dangling reference](#6-vấn-đề-6)
7. [Liên kết với phát hiện Dilution Math trước đó](#7-liên-kết-dilution-math)
8. [Lộ trình Sprint 47 hoàn chỉnh](#8-lộ-trình-hoàn-chỉnh)
9. [Checklist DoD cuối cùng](#9-checklist-dod)

---

## 1. Vấn đề 1 — S47-1 tái tạo bug index misalignment

### Phát hiện

Ở review trước, hội đồng đã xác định và vá một bug nghiêm trọng: `df_val.iterrows()` dùng `row_i` để index vào `val_preds[row_i]` — nếu `prepare_data()` gọi `dropna()` bên trong, mảng ngắn hơn DataFrame gốc, gây `IndexError` hoặc lệch dữ liệu âm thầm. Giải pháp là `prepare_data_with_index()` — wrapper giữ nguyên index gốc.

Task S47-1 (sửa Inner CV sang `PurgedTimeSeriesSplit`) viết:

```python
# MỚI (cắt theo Date, có 16 ngày purge):
purged_splitter = PurgedTimeSeriesSplit(n_splits=n_inner, purge_days=16)
for tr_idx, val_idx in purged_splitter.split(df_train):
    df_inner_tr = df_train.iloc[tr_idx]
    df_inner_val = df_train.iloc[val_idx]
    X_tr, y_tr = self.prepare_data(df_inner_tr, target_col)   # ← bản THƯỜNG
    X_v, y_v = self.prepare_data(df_inner_val, target_col)     # ← bản THƯỜNG
    dates_v = df_inner_val['date'].values                      # ← lấy từ df GỐC
```

Đoạn code sau đó trong `_inner_cv()` (đã tồn tại từ trước) dùng `dates_v[i]` để nhóm theo ngày:
```python
for i, pred in enumerate(preds):
    d = dates_v[i]
    ...
```

Nếu `prepare_data()` loại bỏ dòng NaN bên trong, `preds` (từ `X_v`, đã bị dropna) sẽ **ngắn hơn** `dates_v` (lấy từ `df_inner_val` gốc, chưa dropna) — chính xác đúng cơ chế bug đã vá trước đó, chỉ khác vị trí xảy ra (Inner CV thay vì Outer OOS eval).

### Giải pháp — Dùng `prepare_data_with_index()` nhất quán ở mọi nơi

```python
# Trong _inner_cv() — SỬA để dùng wrapper đã có sẵn, không viết lại logic mới
purged_splitter = PurgedTimeSeriesSplit(n_splits=n_inner, purge_days=16)

for tr_idx, val_idx in purged_splitter.split(df_train):
    df_inner_tr  = df_train.iloc[tr_idx]
    df_inner_val = df_train.iloc[val_idx]

    X_tr, y_tr = self.prepare_data(df_inner_tr, target_col)
    # Dùng prepare_data_with_index() cho phần VAL vì cần map ngược về date
    X_v, y_v, val_kept_idx = self.prepare_data_with_index(df_inner_val, target_col)

    # dates_v PHẢI lấy từ val_kept_idx, không lấy trực tiếp từ df_inner_val gốc
    dates_v = df_inner_val.loc[val_kept_idx, 'date'].values

    n_dropped = len(df_inner_val) - len(val_kept_idx)
    if n_dropped > 0:
        logger.warning(
            f"[Inner CV] prepare_data() loại {n_dropped}/{len(df_inner_val)} "
            f"dòng khỏi inner val fold. Đã đồng bộ dates_v theo val_kept_idx."
        )

    # ... phần còn lại của _inner_cv() giữ nguyên, preds/dates_v/y_v giờ đã khớp độ dài
```

**Nguyên tắc chung cần ghi vào coding convention của dự án:** Bất kỳ chỗ nào cần map ngược dự đoán về `date`/`number` gốc (để group theo ngày, log audit, hay tính PnL theo basket), **bắt buộc** dùng `prepare_data_with_index()`, không dùng `prepare_data()` trần. Đây là nguồn gốc của ít nhất 2 bug riêng biệt đã phát hiện (Outer OOS eval trước đây, và Inner CV lần này) — nên viết thành rule code review cố định.

**DoD Vấn đề 1:**
- [ ] `_inner_cv()` dùng `prepare_data_with_index()` cho phần val, không dùng `prepare_data()` trần
- [ ] `dates_v` lấy từ `val_kept_idx`, không lấy trực tiếp từ `df_inner_val` gốc
- [ ] Log warning khi có dòng bị drop, tương tự pattern đã áp dụng ở Outer OOS eval
- [ ] Thêm vào coding convention: mọi chỗ cần index-mapping ngược PHẢI dùng `prepare_data_with_index()`
- [ ] Unit test: tạo `df_inner_val` có chèn NaN ở vị trí giữa (không phải đầu/cuối), xác nhận `dates_v`, `y_v`, `preds` cùng độ dài và đúng thứ tự sau khi sửa

---

## 2. Vấn đề 2 — S47-3 mâu thuẫn về nguồn đọc P_abs

### Phát hiện

Task S47-3's code snippet đọc trực tiếp `_threshold.json`:
```python
threshold_file = best_champion_file.replace(".json", "_threshold.json")
if os.path.exists(threshold_file):
    ...
    p_abs = float(th_data.get("p_abs_oos_p10", 0.0))
```

Nhưng ghi chú "Tích hợp vào Pipeline" ngay dưới Task S47-4 lại nói:
```
model_inference.py: Đọc cache/cio_confidence_thresholds.json thay vì _threshold.json trực tiếp.
```

Hai đoạn này **mâu thuẫn trực tiếp** — không rõ Task S47-3 cuối cùng đọc từ nguồn nào, và không có fallback chain tường minh giữa hai nguồn.

### Giải pháp — Fallback chain rõ ràng, code hợp nhất

```python
# model_inference.py — run_m1_m2_inference(), phiên bản hợp nhất

def resolve_p_abs(model_key: str, best_champion_file: str) -> tuple[float, str]:
    """
    Xác định P_abs theo thứ tự ưu tiên:
    1. CIO Override qua env var (can thiệp tay, ưu tiên tuyệt đối)
    2. CIO Advisor cache (cache/cio_confidence_thresholds.json) — nguồn CHÍNH
    3. _threshold.json p10 (fallback nếu CIO Advisor chưa chạy hoặc file thiếu stream này)
    4. 0.0 — fallback cuối cùng (không lọc, backward-compat cho giai đoạn migration)

    Trả về (p_abs, source) để log rõ ràng nguồn nào đang được dùng.
    """
    import os, json

    env_key = f"CIO_P_ABS_{model_key.upper().replace('-', '_')}"
    env_override = os.environ.get(env_key)
    if env_override:
        return float(env_override), "env_override"

    cio_cache_path = "cache/cio_confidence_thresholds.json"
    if os.path.exists(cio_cache_path):
        with open(cio_cache_path) as f:
            cio_data = json.load(f)
        if model_key in cio_data and "p_abs" in cio_data[model_key]:
            return float(cio_data[model_key]["p_abs"]), "cio_advisor"

    threshold_file = best_champion_file.replace(".json", "_threshold.json")
    if os.path.exists(threshold_file):
        with open(threshold_file) as f:
            th_data = json.load(f)
        if "p_abs_oos_p10" in th_data:
            return float(th_data["p_abs_oos_p10"]), "threshold_json_p10_fallback"

    return 0.0, "no_source_found"


# Trong run_m1_m2_inference():
p_abs, p_abs_source = resolve_p_abs(model_key, best_champion_file)
if p_abs_source == "no_source_found":
    logger.warning(
        f"[CONFIDENCE-GATE] {model_key}: Không tìm thấy nguồn P_abs nào "
        f"(env/CIO/threshold.json). Đang chạy KHÔNG LỌC — cần kiểm tra."
    )
else:
    logger.info(f"[CONFIDENCE-GATE] {model_key}: P_abs={p_abs:.4f} (nguồn: {p_abs_source})")
```

**DoD Vấn đề 2:**
- [ ] `resolve_p_abs()` tồn tại, thay thế cả 2 đoạn code rời rạc trong tài liệu gốc
- [ ] Log rõ ràng nguồn P_abs đang dùng (`env_override` / `cio_advisor` / `threshold_json_p10_fallback` / `no_source_found`)
- [ ] Warning riêng khi rơi vào `no_source_found` — đây là tín hiệu cần điều tra, không phải trạng thái bình thường

---

## 3. Vấn đề 3 — Retrain gate sau S47-1

### Phát hiện

Sau khi sửa `_inner_cv()` sang `PurgedTimeSeriesSplit`, **hàm mục tiêu Optuna thay đổi hoàn toàn** — điểm số nội bộ mà Optuna tối ưu trước đây (bị leakage, "ảo giác" cao) không còn phản ánh đúng. Mọi champion hiện có (được chọn dựa trên gene tối ưu theo hàm mục tiêu CŨ) đều cần **retrain lại từ đầu** để Task S47-2's `p_abs_oos_p10` có ý nghĩa thực. Điều này không được nêu thành gate bắt buộc trong DoD gốc.

### Giải pháp

```python
# scripts/verify_post_s47_1_retrain.py
"""
Xác nhận mọi champion hiện tại được train SAU KHI S47-1 (PurgedTimeSeriesSplit)
đã được áp dụng — không dùng champion cũ (leakage) để tính P_abs.
"""
import json, glob
from pathlib import Path

S47_1_DEPLOY_TIMESTAMP = "2026-08-13T00:00:00"  # Điền đúng thời điểm deploy S47-1

def verify_champions_post_leak_fix():
    errors = []
    for f in glob.glob("models_champion/*_threshold.json"):
        data = json.loads(Path(f).read_text())
        trained_at = data.get("lineage", {}).get("trained_at", "")
        if trained_at < S47_1_DEPLOY_TIMESTAMP:
            errors.append(
                f"{f}: trained_at={trained_at} — TRƯỚC khi S47-1 deploy. "
                f"p_abs_oos_p10 (nếu có) KHÔNG đáng tin cậy — cần retrain."
            )
    return errors
```

**DoD Vấn đề 3:**
- [ ] Toàn bộ 18 stream retrain SAU KHI S47-1 deploy
- [ ] `verify_champions_post_leak_fix()` PASS trước khi chạy Task S47-2/S47-4
- [ ] Ghi rõ trong Priority Queue: `S47-1 → [RETRAIN TOÀN BỘ 18 STREAM] → S47-2 → ...`

---

## 4. Vấn đề 4 — P_abs fallback đảo ngược logic an toàn

### Phát hiện

```python
p_abs_value = float(np.percentile(oos_probs, 10)) if oos_probs else 0.0
```

Nếu `oos_probs` rỗng — nghĩa là trong toàn bộ giai đoạn OOS certification, stream này **chưa từng có một lần allocated nào** — code hiện tại default `P_abs = 0.0` (không lọc gì, đánh mọi xác suất). Đây là **ngược logic an toàn**: một stream chưa từng chứng minh được bất kỳ bet nào đáng tin cậy trong OOS lẽ ra nên mặc định **rất thận trọng** (P_abs cao, gần như luôn PASS), không phải mặc định **mở toang** (P_abs=0, đánh mọi thứ).

### Giải pháp

```python
p_abs_value = (
    float(np.percentile(oos_probs, 10))
    if oos_probs
    else 1.0  # An toàn: nếu chưa từng có bet nào trong OOS, mặc định KHÔNG BAO GIỜ đánh
              # cho đến khi có đủ dữ liệu OOS để tính P_abs thực sự.
)

p_abs_method = "oos_percentile_10" if oos_probs else "no_oos_data_default_block"
```

**DoD Vấn đề 4:**
- [ ] Fallback khi `oos_probs` rỗng đổi thành `1.0` (chặn hoàn toàn), không phải `0.0`
- [ ] `p_abs_method` ghi rõ `"no_oos_data_default_block"` để CIO/dashboard phân biệt được đây là trạng thái "chưa đủ dữ liệu" chứ không phải "đã tính toán và cho phép đánh tự do"

---

## 5. Vấn đề 5 — Thuật toán CIO Advisor cần code-ready

### Phát hiện

Toàn bộ logic cốt lõi của `compute_p_abs()` — vốn được mô tả là thay thế cho phương pháp p10 "thô" — chỉ có một dòng comment: *"Dùng binary search / percentile scan trên tập OOS để tìm điểm tối ưu"*. Đây là phần quan trọng nhất của Tầng 2 nhưng lại là phần thiếu chi tiết nhất.

### Giải pháp — Implement đầy đủ theo đúng mô tả win-rate breakeven

```python
# src/strategy/cio_confidence_advisor.py

import json
import glob
import numpy as np
from datetime import datetime
from pathlib import Path


class CIOConfidenceAdvisor:
    """
    CIO Agent tự động phân tích OOS audit logs và quyết định P_abs
    cho từng stream. Không fix cứng — học từ dữ liệu thực tế.
    """

    def __init__(self, cache_path: str = "cache/cio_confidence_thresholds.json"):
        self.cache_path = cache_path

    def _load_oos_trades(self, stream: str, lookback_months: int) -> list:
        """Đọc toàn bộ trade đã allocated trong OOS audit log của stream."""
        audit_files = glob.glob(f"models_champion/*{stream}*_oos_audit.jsonl")
        if not audit_files:
            return []

        cutoff = datetime.now().replace(day=1)
        # Lùi lại lookback_months tháng
        for _ in range(lookback_months):
            cutoff = (cutoff.replace(day=1) - __import__("datetime").timedelta(days=1)).replace(day=1)

        trades = []
        for f in audit_files:
            for line in Path(f).read_text().splitlines()[1:]:  # bỏ header
                t = json.loads(line)
                if t.get("allocated") and t.get("date", "") >= cutoff.isoformat()[:10]:
                    trades.append(t)
        return trades

    def compute_p_abs(self, stream: str,
                      lookback_months: int = 3,
                      breakeven_win_rate: float = None,
                      min_sample_size: int = 30) -> dict:
        """
        Tìm P_abs thấp nhất mà tại đó win-rate của các trade có prob >= P_abs
        vẫn vượt breakeven_win_rate. Dùng percentile scan (đơn giản, ổn định
        hơn binary search vì hàm win-rate-theo-threshold không đơn điệu tuyệt đối).

        breakeven_win_rate: nếu None, tự tính từ payout config của stream
        (win_rate cần thiết = cost / payout).
        """
        trades = self._load_oos_trades(stream, lookback_months)

        if len(trades) < min_sample_size:
            return {
                "p_abs": 1.0,  # Chưa đủ dữ liệu → mặc định chặn (nhất quán Vấn đề 4)
                "method": "insufficient_sample_default_block",
                "n_trades": len(trades),
            }

        if breakeven_win_rate is None:
            # Tự suy ra từ chính dữ liệu trade (payout ratio ẩn trong pnl/cost)
            breakeven_win_rate = self._infer_breakeven(trades)

        probs = np.array([t["proba"] for t in trades])
        hits = np.array([1 if t["hit"] else 0 for t in trades])

        # Scan qua các percentile từ thấp đến cao, tìm điểm THẤP NHẤT
        # mà tại đó win-rate của {trade có prob >= ngưỡng} vượt breakeven.
        candidate_percentiles = np.arange(5, 100, 5)
        best_p_abs = 1.0  # Mặc định an toàn nếu không tìm được điểm nào đạt

        for pct in candidate_percentiles:
            threshold = np.percentile(probs, pct)
            mask = probs >= threshold
            if mask.sum() < min_sample_size:
                continue  # Không đủ mẫu ở ngưỡng này để tin cậy
            win_rate_at_threshold = hits[mask].mean()
            if win_rate_at_threshold >= breakeven_win_rate:
                best_p_abs = float(threshold)
                break  # Percentile scan từ thấp lên — điểm đầu tiên đạt là điểm THẤP NHẤT hợp lệ

        return {
            "p_abs": best_p_abs,
            "method": "oos_audit_win_rate_scan",
            "breakeven_win_rate_used": round(breakeven_win_rate, 4),
            "n_trades": len(trades),
            "lookback_months": lookback_months,
        }

    def _infer_breakeven(self, trades: list) -> float:
        """
        Suy breakeven win-rate từ chính tỷ lệ payout/cost quan sát được
        trong data (dùng trade có hit=True để suy ra payout ratio thực tế).
        """
        hit_trades = [t for t in trades if t["hit"] and t.get("pnl", 0) > 0]
        miss_trades = [t for t in trades if not t["hit"] and t.get("pnl", 0) < 0]
        if not hit_trades or not miss_trades:
            return 0.30  # Fallback thận trọng nếu không đủ dữ liệu suy luận

        avg_win = np.mean([t["pnl"] for t in hit_trades])
        avg_loss = abs(np.mean([t["pnl"] for t in miss_trades]))
        # breakeven: win_rate * avg_win = (1-win_rate) * avg_loss
        # → win_rate = avg_loss / (avg_win + avg_loss)
        return avg_loss / (avg_win + avg_loss)

    def run_full_advisory(self, streams: list) -> dict:
        results = {}
        for stream in streams:
            result = self.compute_p_abs(stream)
            result["computed_at"] = str(datetime.now())
            results[stream] = result

        Path(self.cache_path).parent.mkdir(parents=True, exist_ok=True)
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        return results
```

**DoD Vấn đề 5:**
- [ ] `compute_p_abs()` implement đầy đủ percentile scan, không còn là stub
- [ ] `_infer_breakeven()` tự suy breakeven win-rate từ chính data, không hardcode
- [ ] Khi mẫu không đủ (`min_sample_size`), fallback về `p_abs=1.0` (nhất quán với Vấn đề 4, không phải 0.0)
- [ ] Test: với dữ liệu mock có win-rate rõ ràng tăng theo probability, `compute_p_abs()` tìm đúng điểm breakeven

---

## 6. Vấn đề 6 — Verify daily_penalty không để lại dangling reference

### Phát hiện

Tầng 0 ghi "Đã xóa `daily_penalty` khỏi Optuna Search Space". Nhưng công thức phạt khi sudden-death trigger (trong nhánh bankruptcy của `_inner_cv()`, tồn tại từ Sprint 42) có dạng:
```python
penalty = -1_000_000 - (total_days - survival_days) * daily_penalty
```
Nếu chỉ xóa dòng `trial.suggest_float("daily_penalty", ...)` mà không cập nhật công thức này, `daily_penalty` sẽ rơi về giá trị mặc định trong `params.get("daily_penalty", 10000.0)` — vẫn hoạt động nhưng không còn là tham số tiến hóa, chỉ là hằng số ẩn không ai theo dõi.

### Giải pháp — Verify, không giả định

```bash
# Chạy kiểm tra grep xác nhận không còn tham chiếu treo
grep -n "daily_penalty" src/strategy/trainers/base_stream_trainer.py
```

Nếu còn xuất hiện trong công thức penalty mà không còn trong Optuna search space, quyết định rõ ràng một trong hai:
1. Đặt `daily_penalty` thành hằng số cố định có ghi chú lý do (giữ nguyên công thức, chỉ không tiến hóa nó nữa), hoặc
2. Đơn giản hóa công thức penalty bỏ hẳn thành phần này: `penalty = -1_000_000 * (1 - survival_days/total_days)` — phạt theo tỷ lệ ngày sống sót, không cần thêm hệ số riêng.

**DoD Vấn đề 6:**
- [ ] Chạy `grep -n "daily_penalty"` xác nhận không còn dangling reference
- [ ] Nếu còn, quyết định rõ ràng giữ hằng số có ghi chú hoặc đơn giản hóa công thức
- [ ] Update comment trong code giải thích quyết định

---

## 7. Liên kết với phát hiện Dilution Math trước đó

Sprint 47's Tầng 0 đã giảm `kelly_fraction` max từ 0.30 xuống 0.15 — đây là bước đi đúng hướng, **bổ sung cho** (không thay thế) phát hiện Dilution Math ở phiên trước: basket rộng (`thr_pct` bị khóa ở [80,93]) khiến edge-per-trade âm, và Kelly compounding khuếch đại edge âm đó thành sụp đổ hình học. Giảm `kelly_fraction` max làm chậm tốc độ sụp đổ, nhưng **không giải quyết gốc rễ vấn đề edge âm do basket quá rộng**.

**Khuyến nghị:** Sprint 47 nên đồng thời áp dụng khuyến nghị mở rộng `thr_pct` search space (80→99) từ phiên trước, nếu chưa làm. Hai fix này bổ trợ nhau — giảm kelly_fraction mà không mở thr_pct chỉ trì hoãn vấn đề, không giải quyết dứt điểm.

---

## 8. Lộ trình Sprint 47 hoàn chỉnh

```
Tầng 0 (đã xong)
├── Xóa daily_penalty khỏi search space
│   └── [BỔ SUNG] Verify không dangling reference (Vấn đề 6)
└── Kelly fraction max 0.30 → 0.15
    └── [GHI CHÚ] Bổ trợ, không thay thế fix thr_pct search space (Vấn đề 7)

Tầng 1 — Critical
├── S47-1: Fix Inner CV leakage
│   └── [SỬA] Dùng prepare_data_with_index(), không dùng prepare_data() trần (Vấn đề 1)
├── [MỚI] RETRAIN TOÀN BỘ 18 STREAM — gate bắt buộc (Vấn đề 3)
│   └── verify_champions_post_leak_fix() PASS
├── S47-2: Export P_abs vào _threshold.json
│   └── [SỬA] Fallback rỗng → 1.0, không phải 0.0 (Vấn đề 4)
└── S47-3: Inference Engine đọc P_abs
    └── [SỬA] resolve_p_abs() với fallback chain rõ ràng (Vấn đề 2)

Tầng 2 — CIO Dynamic
└── S47-4: CIO Advisor
    └── [SỬA] compute_p_abs() implement đầy đủ, không còn stub (Vấn đề 5)

Tầng 3 — Monitoring
└── S47-5: Dashboard Confidence Gate
    └── [BỔ SUNG] Cần nguồn dữ liệu "today's gate status" — log vào
        cache/today_confidence_status.json từ chính S47-3 khi chạy
        inference, để Dashboard có p_max thực tế của ngày hôm đó
```

---

## 9. Checklist DoD cuối cùng

```
□ _inner_cv() dùng prepare_data_with_index(), test với NaN ở giữa dataset PASS
□ Toàn bộ 18 stream retrain SAU s47-1, verify_champions_post_leak_fix() PASS
□ p_abs_oos_p10 fallback = 1.0 khi oos_probs rỗng (không phải 0.0)
□ resolve_p_abs() hợp nhất fallback chain, không còn 2 code path mâu thuẫn
□ CIOConfidenceAdvisor.compute_p_abs() implement đầy đủ percentile scan
□ grep "daily_penalty" xác nhận không còn dangling reference
□ cache/today_confidence_status.json tồn tại, Dashboard đọc được p_max thực tế
□ Xác nhận thr_pct search space đã mở rộng (liên kết phiên Dilution Math trước)
□ Log Live Trading hiển thị đúng nguồn P_abs (env/cio_advisor/threshold_fallback)
```

---

*Bản hoàn thiện được xây dựng bởi Hội đồng chuyên gia AI dựa trên Sprint 47 gốc*
*Version: 2.0 | Liên kết: dilution-math-diagnosis-sprint43.md · sprint42-final-completion-plan.md*
