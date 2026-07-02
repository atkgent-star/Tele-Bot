# WFO Sprint v2.5 — Chẩn Đoán "Không Thể Tạo Champion Mới" & Execution Plan Sửa Lỗi
*Hội đồng chuyên gia: ML Engineer · MLOps Architect · Data Engineer*
*Đối tượng: `run_infinite_loop()` trong WFO_SPRINT_PLAN_v2.md*
*Status: Diagnosis complete — Ready for fix execution*

---

## NGUYÊN TẮC THỰC THI

1. Đọc toàn bộ phần Chẩn đoán trước khi sửa bất kỳ dòng code nào.
2. Sửa theo đúng thứ tự Gap A → B → C → E → F. Không đảo thứ tự.
3. Mỗi Gap có smoke test riêng. Chỉ chuyển Gap tiếp theo khi smoke test hiện tại PASS.
4. Không tự sáng tác threshold mới. Nếu cần thay đổi hằng số, phải nêu lý do rõ ràng.

---

## MỤC LỤC

1. [Tóm tắt chẩn đoán](#1-tóm-tắt-chẩn-đoán)
2. [Gap A — Index misalignment gây crash (Blocking, ưu tiên 1)](#2-gap-a)
3. [Gap B — Thư mục models/ chưa tồn tại](#3-gap-b)
4. [Gap C — Toán học fold-skip chưa đúng](#4-gap-c)
5. [Gap E — Thứ tự phụ thuộc partition chưa được enforce](#5-gap-e)
6. [Gap F — Silent no-op khi folds rỗng](#6-gap-f)
7. [Smoke Test tổng hợp](#7-smoke-test-tổng-hợp)
8. [Checklist trước khi chạy lại full training](#8-checklist)

---

## 1. Tóm tắt chẩn đoán

| Gap | Vị trí | Loại lỗi | Triệu chứng |
|---|---|---|---|
| A | Vòng lặp OOS eval trong `run_infinite_loop()` | Crash (IndexError) hoặc PnL sai âm thầm | **Nghi phạm chính** — dừng training giữa chừng |
| B | `db_path = "sqlite:///models/..."` | Crash môi trường | Lỗi ngay từ fold đầu tiên nếu `models/` chưa tồn tại |
| C | `WFOSplitter.split()` | Logic sai | Fold 0 luôn bị skip; nếu data ngắn → 0 fold |
| E | `df_full = self._get_dataframe()` | Thiếu ràng buộc thứ tự | Data rỗng/cũ nếu partition chưa được build |
| F | `if best_gene and oos_log:` | Thiếu observability | Không log gì khi thất bại — khó debug |

**Cách xác nhận Gap nào đang thực sự xảy ra:** Chạy `scripts/wfo_diagnose.py` (Section 7) trước khi sửa bất cứ gì. Script này sẽ cho biết chính xác quá trình dừng ở đâu.

---

## 2. Gap A — Index misalignment gây crash (Blocking, ưu tiên 1)

### Nguyên nhân

```python
# CODE HIỆN TẠI — CÓ BUG
X_val, y_val_raw = self.prepare_data(df_val, target_col)
val_preds = self.predict_proba_safe(X_val)
threshold = float(np.percentile(val_preds, best_gene["threshold_pct"]))

for row_i, df_row in df_val.iterrows():
    pred = float(val_preds[row_i])           # ← IndexError nếu len(val_preds) < len(df_val)
    hit  = int(y_val_raw.iloc[row_i]) > 0     # ← Sai nếu prepare_data() dropna()
```

Nếu `prepare_data()` loại bỏ dòng có NaN (rất phổ biến khi có ngày nghỉ lễ không xổ số, hoặc feature phong thủy thiếu dữ liệu), `X_val` và `y_val_raw` ngắn hơn `df_val`. Vòng lặp dùng `row_i` (0..N-1 theo `df_val`) để index vào mảng chỉ có M < N phần tử.

### Fix — Giữ index gốc xuyên suốt, không giả định thứ tự

```python
# THAY THẾ TOÀN BỘ ĐOẠN OOS EVAL BẰNG CODE NÀY

def prepare_data_with_index(self, df: pd.DataFrame, target_col: str):
    """
    Wrapper bắt buộc quanh prepare_data() để giữ nguyên index gốc.
    Trả về (X, y, kept_index) — kept_index là index của df TRƯỚC khi bị dropna.
    Dùng hàm này thay vì gọi self.prepare_data() trực tiếp ở bất kỳ đâu
    cần map ngược lại về dòng gốc (OOS eval, logging, backtest).
    """
    X, y = self.prepare_data(df, target_col)
    # X.index và y.index PHẢI là subset của df.index sau khi dropna bên trong prepare_data
    # Nếu prepare_data() reset_index(drop=True) làm mất thông tin gốc, đây sẽ FAIL rõ ràng
    if not X.index.isin(df.index).all():
        raise ValueError(
            "prepare_data() đã làm mất liên kết index với DataFrame gốc "
            "(có thể do reset_index(drop=True) bên trong). "
            "Sửa prepare_data() để KHÔNG reset_index, chỉ dropna()."
        )
    return X, y, X.index


# === ĐOẠN OOS EVAL ĐÃ SỬA ===
X_val, y_val_raw, val_kept_idx = self.prepare_data_with_index(df_val, target_col)
val_preds = self.predict_proba_safe(X_val)
threshold = float(np.percentile(val_preds, best_gene["threshold_pct"]))

n_dropped = len(df_val) - len(val_kept_idx)
if n_dropped > 0:
    logger.warning(
        f"[WFO Fold {fold.fold_id}] prepare_data() đã loại {n_dropped}/{len(df_val)} "
        f"dòng khỏi val set (NaN hoặc thiếu target). Các dòng này KHÔNG được grade."
    )

# Dùng val_kept_idx để lấy đúng dòng tương ứng, KHÔNG dùng iterrows() trên df_val gốc
for pos, orig_idx in enumerate(val_kept_idx):
    df_row  = df_val.loc[orig_idx]
    pred    = float(val_preds[pos])
    allocated = pred > threshold
    hit     = int(y_val_raw.loc[orig_idx]) > 0
    pnl     = (win_payout - cost) if (allocated and hit) else (-cost if allocated else 0)
    oos_log.append({
        "date":         str(df_row.get("date", "")),
        "number":       str(df_row.get("number", df_row.get("number_3d", ""))),
        "fold_id":      fold.fold_id,
        "proba":        round(pred, 6),
        "threshold":    round(threshold, 6),
        "allocated":    allocated,
        "hit":          hit,
        "pnl":          int(pnl),
        "train_period": f"{fold.train_start}→{fold.train_end}",
    })
```

**Bắt buộc kiểm tra `prepare_data()` gốc:** Nếu `prepare_data()` hiện tại có dòng `X = X.reset_index(drop=True)` hoặc `y = y.reset_index(drop=True)` ở bất kỳ đâu, phải xóa dòng đó — reset_index sẽ phá vỡ khả năng map ngược về `df_val`. Tìm bằng:

```bash
grep -n "reset_index" src/trainers/base_stream_trainer.py
```

Nếu tìm thấy `reset_index(drop=True)` bên trong `prepare_data()`, xóa và thay bằng giữ nguyên index (chỉ `dropna()`, không reset).

**DoD Gap A:**
- [ ] `prepare_data_with_index()` được thêm vào `BaseStreamTrainer`
- [ ] Đoạn OOS eval trong `run_infinite_loop()` dùng `val_kept_idx`, không dùng `df_val.iterrows()` trực tiếp
- [ ] Nếu `prepare_data()` có `reset_index(drop=True)` → đã xóa
- [ ] Chạy smoke test A (Section 7.1) → PASS
- [ ] Git commit: `fix(wfo): resolve index misalignment in OOS evaluation loop`

---

## 3. Gap B — Thư mục `models/` chưa tồn tại

### Fix

```python
# Thêm vào ĐẦU run_infinite_loop(), trước khi tạo db_path
import os
os.makedirs("models", exist_ok=True)
os.makedirs("models_champion", exist_ok=True)
os.makedirs("cache/models", exist_ok=True)

db_path = f"sqlite:///models/optuna_wfo_{self.stream_name}.db"
```

**DoD Gap B:**
- [ ] 3 dòng `os.makedirs` xuất hiện đầu `run_infinite_loop()`, trước bất kỳ thao tác file nào
- [ ] Test: xóa thư mục `models/` nếu tồn tại, chạy lại `run_infinite_loop()` với mock data nhỏ → không crash
- [ ] Git commit: `fix(wfo): ensure required directories exist before Optuna storage init`

---

## 4. Gap C — Toán học fold-skip chưa đúng

### Nguyên nhân (đã tính tay)

Với 10 năm data, `n_folds=5`, `val_window_days=365`, `gap_days=16`:
```
step = total_days / 5 ≈ 763 ngày
Fold 0: train_days = step - val_window - gap ≈ 763 - 381 = 382 ngày
382 < 730 (min_train_days)  →  Fold 0 LUÔN bị skip
```

`min_train_days=730` không sửa được vấn đề này — nó chỉ đổi ngưỡng, không đổi cách `step` được tính. Cần đổi thuật toán: **không chia đều step theo `total_days/n_folds`**, mà tính `step` dựa trên phần còn lại SAU KHI trừ đi `min_train_days` bắt buộc cho fold đầu.

### Fix — Tính step dựa trên vùng khả dụng thực sự

```python
def split(self, df: pd.DataFrame) -> Iterator[WFOFold]:
    dates = pd.to_datetime(df['date'].values)
    min_d = dates.min()
    max_d = dates.max()

    cutoff = max_d - pd.Timedelta(days=self.gap_days)

    # ✅ FIX GAP C: Fold đầu tiên phải có train_end tối thiểu tại
    # min_d + min_train_days. Từ đó mới bắt đầu chia step cho các fold còn lại.
    first_train_end = min_d + pd.Timedelta(days=self.min_train_days)
    first_val_start = first_train_end + pd.Timedelta(days=self.gap_days)
    first_val_end   = first_val_start + pd.Timedelta(days=self.val_window_days)

    if first_val_end > cutoff:
        raise ValueError(
            f"Không đủ dữ liệu để tạo dù chỉ 1 fold hợp lệ. "
            f"Cần tối thiểu {self.min_train_days + self.gap_days + self.val_window_days} ngày, "
            f"nhưng chỉ có {(cutoff - min_d).days} ngày khả dụng (sau khi trừ holdout gap)."
        )

    # Vùng còn lại để chia đều cho (n_folds - 1) fold tiếp theo
    remaining_days = (cutoff - first_val_end).days
    step = remaining_days // max(self.n_folds - 1, 1)

    fold_count = 0
    val_end = first_val_end

    for i in range(self.n_folds):
        if i > 0:
            val_end = min(val_end + pd.Timedelta(days=step), cutoff)

        val_start = val_end - pd.Timedelta(days=self.val_window_days)
        train_end = val_start - pd.Timedelta(days=self.gap_days)
        train_days = (train_end - min_d).days

        if train_days < self.min_train_days:
            continue
        if val_start >= val_end:
            continue

        train_idx = np.where((dates >= min_d) & (dates < train_end))[0]
        val_idx   = np.where((dates >= val_start) & (dates <= val_end))[0]

        if len(train_idx) < 100 or len(val_idx) < 30:
            continue

        fold_count += 1
        yield WFOFold(
            fold_id=fold_count,
            train_start=str(min_d.date()),
            train_end=str(train_end.date()),
            val_start=str(val_start.date()),
            val_end=str(val_end.date()),
            train_idx=train_idx,
            val_idx=val_idx,
        )
```

**Kiểm tra lại toán học sau fix:** Với 10 năm data (~3817 ngày khả dụng sau gap), `min_train_days=730`:
```
first_train_end = min_d + 730 ngày
first_val_start = first_train_end + 16 ngày  
first_val_end   = first_val_start + 365 ngày ≈ min_d + 1111 ngày
remaining_days  = 3817 - 1111 = 2706 ngày
step            = 2706 / 4 ≈ 676 ngày (chia cho 4 fold còn lại)
```
Bây giờ fold 0 có `train_days = 730` (đúng bằng minimum) — không bị skip. 5 fold đều hợp lệ.

**DoD Gap C:**
- [ ] `split()` được thay hoàn toàn bằng version mới
- [ ] Test: `list(WFOSplitter(n_folds=5, min_train_days=730).split(df_10years))` trả về đúng 5 fold
- [ ] Test: `folds[0].train_end` có `train_days >= 730` (không còn bị skip)
- [ ] Nếu data quá ngắn: `ValueError` rõ ràng được raise thay vì trả về danh sách rỗng âm thầm
- [ ] Chạy lại toàn bộ `tests/test_wfo_splitter.py` → PASS
- [ ] Git commit: `fix(wfo): correct fold-skip math in WFOSplitter, guarantee n_folds when data sufficient`

---

## 5. Gap E — Thứ tự phụ thuộc partition chưa được enforce

### Fix — Guard rõ ràng thay vì comment suông

```python
def run_infinite_loop(self, loops: int = 1):
    from src.strategy.wfo_splitter import WFOSplitter
    import optuna, json, os
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    os.makedirs("models", exist_ok=True)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache/models", exist_ok=True)

    target_col  = self.get_target_col()
    payout_cfg  = self.get_payout_config()
    cost        = payout_cfg["cost"]
    win_payout  = payout_cfg["payout"]

    # ✅ FIX GAP E: Kiểm tra partition đã được build TRƯỚC khi đọc,
    # KHÔNG chỉ ghi comment mà phải raise lỗi rõ ràng nếu thiếu.
    partition_dir = f"cache/features/{self.stream_name}"
    if not os.path.exists(partition_dir) or len(os.listdir(partition_dir)) == 0:
        raise RuntimeError(
            f"Partition chưa tồn tại tại {partition_dir}. "
            f"Chạy build_and_save_features('{self.stream_name}') trước khi train."
        )

    df_full = self._get_dataframe()

    # ✅ Kiểm tra df_full không rỗng ngay sau khi load
    if df_full is None or len(df_full) == 0:
        raise RuntimeError(
            f"_get_dataframe() trả về DataFrame rỗng cho stream '{self.stream_name}'. "
            f"Kiểm tra lại partition tại {partition_dir}."
        )

    min_expected_days = 730 + 16 + 365  # min_train + gap + 1 val window
    actual_days = (
        pd.to_datetime(df_full['date']).max() - pd.to_datetime(df_full['date']).min()
    ).days
    if actual_days < min_expected_days:
        raise RuntimeError(
            f"df_full chỉ có {actual_days} ngày dữ liệu, cần tối thiểu "
            f"{min_expected_days} ngày để tạo dù chỉ 1 fold WFO hợp lệ."
        )

    logger.info(
        f"[WFO] Loaded {len(df_full)} rows, "
        f"{actual_days} days range for stream '{self.stream_name}'"
    )

    # ... phần còn lại giữ nguyên
```

**DoD Gap E:**
- [ ] `RuntimeError` được raise rõ ràng nếu partition thiếu, thay vì đọc âm thầm dữ liệu rỗng/cũ
- [ ] `RuntimeError` được raise nếu `df_full` rỗng
- [ ] `RuntimeError` được raise nếu số ngày dữ liệu không đủ tối thiểu
- [ ] Log dòng `[WFO] Loaded N rows, M days range` xuất hiện mỗi lần chạy — dùng để xác nhận data đúng kỳ vọng
- [ ] Git commit: `fix(wfo): enforce explicit partition and data sufficiency checks before training`

---

## 6. Gap F — Silent no-op khi folds rỗng

### Fix

```python
# Sau dòng: folds = list(splitter.split(df_full))
folds = list(splitter.split(df_full))

# ✅ FIX GAP F: Raise rõ ràng thay vì im lặng đi tiếp với folds rỗng
if not folds:
    raise RuntimeError(
        f"WFOSplitter trả về 0 fold cho stream '{self.stream_name}'. "
        f"Kiểm tra: đủ dữ liệu chưa (xem log [WFO] Loaded ở trên), "
        f"hoặc min_train_days/gap_days/val_window_days có phù hợp với data range không."
    )

splitter.validate_no_leakage(folds, df_full)
logger.info(f"[WFO] {len(folds)} fold hợp lệ được tạo cho stream '{self.stream_name}'")

oos_log   = []
best_gene = None

# ... training loop giữ nguyên ...

# Sau khi hết loop, TRƯỚC khi check "if best_gene and oos_log":
if best_gene is None or not oos_log:
    raise RuntimeError(
        f"Training loop hoàn thành nhưng không có best_gene hoặc oos_log. "
        f"Điều này KHÔNG nên xảy ra nếu folds không rỗng — kiểm tra exception "
        f"bị nuốt (swallowed) ở đâu đó bên trong vòng lặp fold."
    )

total_oos_pnl = sum(t["pnl"] for t in oos_log)
min_pnl = self.get_min_pnl_to_promote() if hasattr(self, 'get_min_pnl_to_promote') else -999999999

if total_oos_pnl >= min_pnl:
    # ... save champion, giữ nguyên
    pass
else:
    logger.warning(
        f"[WFO] Stream '{self.stream_name}': OOS PnL={total_oos_pnl:,} < min={min_pnl:,}. "
        f"Champion KHÔNG được promote. Đây là hành vi ĐÚNG nếu model thực sự chưa đủ tốt — "
        f"không phải bug."
    )
```

**Lưu ý quan trọng:** Việc "không promote vì PnL dưới ngưỡng" là hành vi **đúng** của một pipeline WFO nghiêm ngặt — khác với "không tạo được champion vì crash/silent-fail". Log phải phân biệt rõ hai trường hợp này để không tốn thời gian debug nhầm hướng.

**DoD Gap F:**
- [ ] `RuntimeError` khi `folds` rỗng
- [ ] `RuntimeError` khi loop hoàn thành nhưng `best_gene is None`
- [ ] Log `[WFO] N fold hợp lệ được tạo` xuất hiện trước loop
- [ ] Warning rõ ràng phân biệt "PnL dưới ngưỡng" (hành vi đúng) vs các lỗi khác
- [ ] Git commit: `fix(wfo): replace silent no-op with explicit errors for observability`

---

## 7. Smoke Test tổng hợp

```python
# scripts/wfo_diagnose.py
"""
Chạy script này TRƯỚC khi sửa bất kỳ Gap nào để xác nhận chính xác
đâu là điểm dừng thực tế trong hệ thống hiện tại.
"""
import sys
import traceback
import pandas as pd
import numpy as np
from pathlib import Path


def diagnose_stream(stream_name: str, module_name: str = "m1"):
    print(f"\n{'='*60}")
    print(f"WFO DIAGNOSIS — stream={stream_name}, module={module_name}")
    print(f"{'='*60}\n")

    # ── Check 1: Partition tồn tại chưa ──
    partition_dir = Path(f"cache/features/{stream_name}")
    print(f"[1/6] Checking partition dir: {partition_dir}")
    if not partition_dir.exists() or len(list(partition_dir.iterdir())) == 0:
        print(f"  ✗ FAIL — Gap E xác nhận: partition không tồn tại hoặc rỗng")
        return "GAP_E_CONFIRMED"
    print(f"  ✓ PASS — {len(list(partition_dir.iterdir()))} files found")

    # ── Check 2: models/ dir ──
    print(f"[2/6] Checking models/ directory")
    models_dir = Path("models")
    if not models_dir.exists():
        print(f"  ✗ FAIL — Gap B xác nhận: models/ chưa tồn tại")
        return "GAP_B_CONFIRMED"
    print(f"  ✓ PASS")

    # ── Check 3: Load data & check size ──
    print(f"[3/6] Loading data via _get_dataframe()")
    try:
        from src.trainers.base_stream_trainer import BaseStreamTrainer
        trainer = BaseStreamTrainer(stream_name=stream_name, module_name=module_name)
        df_full = trainer._get_dataframe()
    except Exception as e:
        print(f"  ✗ FAIL — Exception khi load data: {e}")
        traceback.print_exc()
        return "LOAD_DATA_CRASH"

    if df_full is None or len(df_full) == 0:
        print(f"  ✗ FAIL — Gap E xác nhận: df_full rỗng")
        return "GAP_E_CONFIRMED_EMPTY_DF"

    n_days = (
        pd.to_datetime(df_full['date']).max() - pd.to_datetime(df_full['date']).min()
    ).days
    print(f"  ✓ PASS — {len(df_full)} rows, {n_days} days range")

    # ── Check 4: WFOSplitter sinh được bao nhiêu fold ──
    print(f"[4/6] Testing WFOSplitter.split()")
    from src.strategy.wfo_splitter import WFOSplitter
    splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730)
    try:
        folds = list(splitter.split(df_full))
    except Exception as e:
        print(f"  ✗ FAIL — Exception trong split(): {e}")
        return "SPLIT_CRASH"

    print(f"  Fold count: {len(folds)}")
    if len(folds) == 0:
        print(f"  ✗ FAIL — Gap C xác nhận: 0 fold được tạo, silent no-op (Gap F) sẽ xảy ra")
        return "GAP_C_CONFIRMED"
    if len(folds) < 5:
        print(f"  ⚠ WARNING — Gap C một phần: chỉ {len(folds)}/5 fold (fold đầu bị skip)")
    else:
        print(f"  ✓ PASS — đủ 5 fold")

    # ── Check 5: prepare_data() có làm mất index không ──
    print(f"[5/6] Testing prepare_data() index preservation")
    df_sample = df_full.iloc[folds[0].val_idx].reset_index(drop=True)
    target_col = trainer.get_target_col()
    try:
        X_sample, y_sample = trainer.prepare_data(df_sample, target_col)
    except Exception as e:
        print(f"  ✗ FAIL — Exception trong prepare_data(): {e}")
        return "PREPARE_DATA_CRASH"

    if len(X_sample) != len(df_sample):
        print(
            f"  ✗ FAIL — Gap A xác nhận: prepare_data() trả về {len(X_sample)} dòng "
            f"nhưng input có {len(df_sample)} dòng. Index sẽ bị lệch trong OOS eval!"
        )
        return "GAP_A_CONFIRMED"
    print(f"  ✓ PASS — độ dài khớp ({len(X_sample)} == {len(df_sample)})")

    # ── Check 6: Full run_infinite_loop() thử nghiệm với timeout ngắn ──
    print(f"[6/6] Attempting run_infinite_loop() (this may take a while)...")
    try:
        trainer.run_infinite_loop(loops=1)
        print(f"  ✓ COMPLETED — không có exception")
    except Exception as e:
        print(f"  ✗ FAIL — Exception trong run_infinite_loop(): {type(e).__name__}: {e}")
        traceback.print_exc()
        return "RUN_INFINITE_LOOP_CRASH"

    # ── Check kết quả cuối: champion có được tạo không ──
    champion_files = list(Path("models_champion").glob(f"*{module_name}_{stream_name}_win_*.json"))
    champion_files = [f for f in champion_files if "_threshold" not in f.name]
    if not champion_files:
        print(f"\n  ⚠ Loop hoàn thành nhưng KHÔNG có champion file nào được tạo.")
        print(f"  → Kiểm tra log warning 'OOS PnL < min' — có thể model chưa đủ tốt (không phải bug).")
        return "NO_CHAMPION_BUT_NO_CRASH"

    print(f"\n  ✓✓✓ CHAMPION CREATED: {champion_files[0]}")
    return "SUCCESS"


if __name__ == "__main__":
    stream = sys.argv[1] if len(sys.argv) > 1 else "match2"
    module = sys.argv[2] if len(sys.argv) > 2 else "m1"
    result = diagnose_stream(stream, module)
    print(f"\n{'='*60}")
    print(f"DIAGNOSIS RESULT: {result}")
    print(f"{'='*60}")
```

**Cách dùng:**
```bash
python scripts/wfo_diagnose.py match2 m1
```

Script sẽ dừng lại chính xác ở Gap nào đang thực sự xảy ra và in ra tên Gap tương ứng, thay vì phải đoán.

---

## 8. Checklist trước khi chạy lại full training

```
□ Gap A fixed: prepare_data_with_index() tồn tại, OOS eval dùng val_kept_idx
□ Gap B fixed: os.makedirs() cho models/, models_champion/, cache/models/
□ Gap C fixed: WFOSplitter.split() dùng thuật toán mới, test 5/5 fold pass
□ Gap E fixed: RuntimeError rõ ràng nếu partition/data thiếu hoặc không đủ
□ Gap F fixed: RuntimeError khi folds rỗng hoặc best_gene None
□ scripts/wfo_diagnose.py chạy trả về "SUCCESS" hoặc "NO_CHAMPION_BUT_NO_CRASH"
    (KHÔNG được trả về bất kỳ "*_CRASH" hoặc "*_CONFIRMED" nào)
□ tests/test_wfo_splitter.py — 100% pass với bộ test mới cho Gap C
□ Chạy thử ít nhất 2 stream khác nhau (vd match2, top2) để xác nhận
    fix không chỉ đúng cho 1 trường hợp cụ thể
```

---

## XỬ LÝ LỖI — BẢNG TRA CỨU

| Tình huống | Hành động |
|---|---|
| `wfo_diagnose.py` trả về `GAP_A_CONFIRMED` | Bắt buộc sửa Gap A trước. Không sửa gap khác trước. |
| `wfo_diagnose.py` trả về `GAP_C_CONFIRMED` | Kiểm tra `actual_days` — nếu quá ngắn do thiếu data thật (không phải bug), cần thu thập thêm data trước khi sửa code. |
| Sau khi sửa hết 5 Gap vẫn `NO_CHAMPION_BUT_NO_CRASH` | Đây là hành vi đúng — model thực sự chưa đạt `min_pnl`. Không phải bug, cần cải thiện feature/gene. |
| `prepare_data_with_index()` raise `ValueError` về mất index | Tìm và xóa `reset_index(drop=True)` bên trong `prepare_data()` gốc. |
| Smoke test PASS nhưng production vẫn không tạo champion | Chạy lại `wfo_diagnose.py` trên đúng stream đang gặp vấn đề trong production, không giả định tất cả stream giống nhau. |

---

*Chẩn đoán và execution plan được tạo bởi Hội đồng chuyên gia AI*
*WFO Sprint v2.5 | 2026-06-30*
