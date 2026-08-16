# Sprint 44: V5 Swarm WFO — Nâng Cấp Pipeline Multi-Agent Trade Mù

> **Metadata**
> - **Tạo lúc**: 2026-07-21
> - **Tác giả**: ML Engineer Council (ABI Framework) — v2.0 (Council Reviewed)
> - **Trạng thái**: ⏳ READY TO IMPLEMENT
> - **Ưu tiên**: P0 — Nền tảng bắt buộc trước khi train lại bất kỳ model nào
> - **Ref**: Conversation 14e42a08 | `.brain` v2.5.0 | `base_stream_trainer.py`, `m8_consensus_engineer.py`

## 🎯 Mục tiêu Sprint

Chuyển đổi hoàn toàn pipeline WFO từ kiến trúc **1-Champion duy nhất (Single Agent)** sang kiến trúc **V5 Swarm (Multi-Agent)**, trong đó:

1. Tất cả Agent có **Net PnL > 0** (không phải Fitness Score âm) ở giai đoạn Validation đều được phép Trade Mù (OOS Test).
2. Tất cả Agent **sống sót qua OOS** (không cháy tài khoản) được lưu thành **Champion độc lập** trong `models_champion/`.
3. **M8 Consensus** và **A_Allocator** học từ toàn bộ tập Champion Swarm, được sắp xếp bởi **PRUDEX Score** thay vì chỉ Net PnL.

---

## 🚨 Vấn Top được phát hiện (Root Cause Analysis)

| ID | Vấn Top | File | Dòng | Mức độ |
|----|--------|------|------|--------|
| BUG-S0 | `_inner_cv` gọi `prepare_data()` → ghi đè `self.encode_maps` → **Data Leakage tinh vi** vào validation fold | `base_stream_trainer.py` | ~931 | 🔴 Critical |
| BUG-S1 | `get_min_pnl_to_promote()` = `-999,999,999` → Zombie lỗ vẫn được promote | `base_stream_trainer.py` | 170 | 🔴 Critical |
| BUG-S2 | `best_gene` bị ghi đè mỗi kiếp → Chỉ dùng Gene kiếp cuối, bỏ phí 4 kiếp trước | `base_stream_trainer.py` | 968 | 🔴 Critical |
| BUG-S3 | Optuna lưu Fitness Score (đã trừ penalty), không lưu Net PnL thô → Không thể lọc "PnL > 0" | `base_stream_trainer.py` | 935 | 🟡 High |
| BUG-S4 | `get_champions()` sort theo `net_pnl` → Bốc Hit bạc khát nước (Drawdown 80%) | `m8_consensus_engineer.py` | 59 | 🟡 High |
| BUG-S5 | Không có Correlation Filter → Swarm gồm các Gene giống nhau, mất tính đa dạng | Chưa tồn tại | — | 🟢 Medium |

---

## 📋 Danh sách Tasks (Version 2 — Hội Đồng Xét Duyệt)

> Kế hoạch được hoàn thiện sau buổi họp hội đồng 3 chuyên gia: **ML Engineer**, **AI Engineer**, **Data Scientist**.

---

### TẦNG 0 — Hotfix (Thực hiện ngay, không cần train)

---

#### Task S44-0 — Fix Encode Maps Leakage trong `_inner_cv` [ML Engineer]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Hàm `_inner_cv()` (~dòng 780–850)

**Vấn Top**:
Hàm `_inner_cv` gọi `self.prepare_data()` → hàm này ghi thông tin encoding categorical vào `self.encode_maps` của **toàn bộ object** dựa trên dữ liệu inner fold. Khi hàm train cuối cùng chạy, `self.encode_maps` đã bị "nhiễm" bởi thông tin validation → **Data Leakage tinh vi**.

**Giải pháp**:
```python
# Trong _inner_cv: Backup và restore encode_maps sau mỗi lần gọi
_backup_maps = copy.deepcopy(self.encode_maps) if self.encode_maps else None
try:
    X_tr, y_tr = self.prepare_data(df_inner_tr, target_col)
    X_val, y_val = self.prepare_data(df_inner_val, target_col)
    ...
finally:
    self.encode_maps = _backup_maps  # Restore về trạng thái ban đầu
```

**DoD**: `self.encode_maps` sau khi `_inner_cv` chạy xong phải **giống hệt** trước khi gọi. Unit test: backup/restore.

---

### TẦNG 1 — Foundation (Chuẩn bị nền tảng cho Swarm)

---

#### Task S44-1 — Tách Net PnL khỏi Fitness Score trong Optuna [ML Engineer]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Hàm `optuna_objective()` (dòng ~931–935)

**Hiện tại:**
```python
inner_pnls = self._inner_cv(
    df_inner_train, target_col, params,
    cost=cost, win_payout=win_payout, n_inner=3
)
return float(np.mean(inner_pnls))  # Đây là fitness (đã cộng penalty DD), KHÔNG phải Net PnL
```

**Sửa thành:**
```python
inner_results = self._inner_cv(
    df_inner_train, target_col, params,
    cost=cost, win_payout=win_payout, n_inner=3,
    return_detail=True  # Thêm flag để _inner_cv trả về cả net_pnl và fitness
)
# Tách riêng 2 con số
net_pnl    = float(np.mean([r["net_pnl"]    for r in inner_results]))
fitness    = float(np.mean([r["fitness"]    for r in inner_results]))

# Lưu net_pnl vào Optuna user_attrs để có thể truy vấn sau
trial.set_user_attr("net_pnl", net_pnl)
trial.set_user_attr("inner_win_rate", float(np.mean([r["win_rate"] for r in inner_results])))

return fitness  # Optuna vẫn optimize bằng fitness_score
```

**DoD**: `study.trials[i].user_attrs["net_pnl"]` tồn tại và chính xác sau mỗi trial.

---

#### Task S44-2 — Fix `get_min_pnl_to_promote()` từ `-999M` về `0` [ML Engineer]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Dòng 168–170

**Hiện tại:**
```python
def get_min_pnl_to_promote(self) -> float:
    """Hook để override điều kiện promote (Top3 cho phép PnL âm)."""
    return -999999999.0
```

**Sửa thành:**
```python
def get_min_pnl_to_promote(self) -> float:
    """Chỉ promote Champion khi OOS Net PnL > 0 (Không lỗ tiền thật).
    Override trong subclass nếu stream có yêu cầu ngưỡng khác.
    """
    return 0.0
```

**DoD**: Không có file nào có tên `_win_-xxxx.json` được tạo mới sau khi fix.

---

### TẦNG 2 — Swarm Core (Thu thập & Chạy OOS)

---

#### Task S44-3 — Thu thập Top-K Swarm Candidates từ mỗi Fold [ML Engineer]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Vòng lặp `for fold in folds:` (dòng ~878), thay logic `best_gene = study.best_params` (dòng 968)

**Hiện tại:**
```python
best_gene = study.best_params       # ← GHI ĐÈ LIÊN TỤC! Gene fold 1,2,3,4 bị mất
_best_value = study.best_value
logger.info(f"  Best gene: {best_gene} | Inner PnL: {_best_value:.0f}")
del study
```

**Sửa thành:**
```python
# Thu thập Top-K gene có net_pnl > 0 từ fold này
SWARM_TOP_K = int(os.environ.get("SWARM_TOP_K", 5))
fold_candidates = []
positive_trials = [
    t for t in study.trials
    if t.state.name == "COMPLETE" and t.user_attrs.get("net_pnl", -999) > 0
]
positive_trials.sort(key=lambda t: t.user_attrs.get("net_pnl", 0), reverse=True)
for t in positive_trials[:SWARM_TOP_K]:
    fold_candidates.append({
        "params":   t.params,
        "net_pnl":  t.user_attrs.get("net_pnl", 0),
        "fold_id":  fold.fold_id,
    })

if fold_candidates:
    swarm_candidates.extend(fold_candidates)
    logger.info(f"  [Swarm] Fold {fold.fold_id}: +{len(fold_candidates)} candidates (net_pnl > 0)")
else:
    # Fallback: Nếu không có gene nào dương, lấy best_gene cũ để tránh mất hoàn toàn
    logger.warning(f"  [Swarm] Fold {fold.fold_id}: Không có gene nào có net_pnl > 0. Dùng best_gene làm fallback.")
    swarm_candidates.append({"params": study.best_params, "net_pnl": 0, "fold_id": fold.fold_id})

del study
```

> ⚠️ **Lưu ý**: Khai báo `swarm_candidates = []` trước vòng lặp fold.

**DoD**: Sau 5 folds, `swarm_candidates` không rỗng và có ít nhất 1 gene với net_pnl > 0.

---

#### Task S44-4 — Diversity Filter (Correlation Guard) [ML Engineer]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Sau khi vòng lặp 5 folds kết thúc, trước khi bắt đầu OOS Trade Mù.

**Logic**: Loại bỏ các gene quá giống nhau (Pearson Correlation của vector predict > 0.7) để giữ tính đa dạng của Swarm.

```python
@staticmethod
def _deduplicate_swarm(candidates: list, val_preds_map: dict, threshold: float = 0.7) -> list:
    """
    Loại bỏ gene trùng lặp dựa trên correlation của prediction vector.
    Giữ lại gene có net_pnl cao nhất trong nhóm tương quan.
    // Maximum Diversification Portfolio technique
    """
    kept = []
    for gene_info in candidates:
        gene_key = json.dumps(gene_info["params"], sort_keys=True)
        preds = val_preds_map.get(gene_key)
        if preds is None or len(preds) == 0:
            kept.append(gene_info)  # Giữ nếu không có data để so sánh
            continue

        is_redundant = False
        for kept_gene in kept:
            kept_key  = json.dumps(kept_gene["params"], sort_keys=True)
            kept_preds = val_preds_map.get(kept_key, [])
            if len(kept_preds) == len(preds) and len(preds) > 1:
                corr = np.corrcoef(preds, kept_preds)[0, 1]
                if corr > threshold:
                    is_redundant = True
                    break

        if not is_redundant:
            kept.append(gene_info)

    logger.info(f"  [Diversity Filter] {len(candidates)} → {len(kept)} candidates (threshold={threshold})")
    return kept
```

**DoD**: Số gene trong Swarm giảm xuống sau filter. Không còn gene nào có correlation > 0.7 với gene khác.

---

#### Task S44-5 — OOS Trade Mù cho toàn bộ Swarm (OOS Loop) [ML Engineer]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Logic sau vòng lặp 5 folds (hiện tại là dòng ~1175–1206), thay logic chỉ promote 1 champion.

**Logic mới:**
```
# Thay vì:
if total_oos_pnl >= min_pnl:
    → Train 1 model với best_gene duy nhất
    → Lưu 1 champion

# Thành:
for each gene_info in swarm_candidates (đã qua Diversity Filter):
    1. Ghi đè hyperparams bằng gene này
    2. Train model trên 100% data (full retrain)
    3. Đánh giá Outer Gate (DD, Streak, PnL > 0) trên OOS log của gene đó
    4. Nếu qua Gate:
        → _save_swarm_champion_with_audit(gene, oos_log_gene, gene_hash)
        → champions_promoted += 1
    5. Nếu không qua:
        → Ghi vào Cemetery: gene bị khai tử

if champions_promoted == 0:
    logger.warning("⚠️ Không có Champion nào được promote. Tất cả gene đều thất bại ở Outer Gate.")
```

**Naming convention file mới**:
```
MB_m1_match2_win_4500_a1b2c3d.json  ← thêm 7 ký tự hash của gene params
MB_m1_match2_win_3200_e4f5g6h.json  ← gene khác, cùng stream
```

**DoD**: Sau một lần train, `models_champion/` có thể chứa **nhiều hơn 1 file** `.json` cho cùng 1 stream.

---

#### ~~Task S44-6 — Cleanup Zombie Champions cũ~~ (CANCELLED)
> **Lý do hủy**: Theo chỉ đạo của CIO, KHÔNG xóa các file `_win_-xxxx` hiện có để phục vụ mục đích backtest, đối chiếu lịch sử. Các file zombie cũ sẽ tự bị loại bỏ bởi `get_champions()` sau khi S44-7 được implement (vì chúng có `net_pnl < 0`).

---

### TẦNG 3 — Intelligence Layer (Sử dụng Swarm)

---

#### Task S44-7 — Nâng cấp `get_champions()` dùng PRUDEX [ML Engineer]
**File**: `src/strategy/m8_consensus_engineer.py`
**Vùng sửa**: Hàm `get_champions()` (dòng 58–60)

**Hiện tại:**
```python
# Sort theo net_pnl (hoặc auc tuỳ metrics Leaderboard)
sorted_entries = sorted(filtered_entries, key=lambda x: x.get("net_pnl", 0), reverse=True)
top_k = sorted_entries[:K]
```

**Sửa thành:**
```python
# Lọc: Chỉ nhận Champion đã qua OOS với net_pnl > 0 (loại zombie)
filtered_entries = [e for e in filtered_entries if e.get("net_pnl", -1) > 0]

if not filtered_entries:
    raise ValueError(
        f"Không có Champion nào có net_pnl > 0 cho stream '{target_stream}'. "
        "Cần chạy lại WFO với V5 Swarm để sinh Champion hợp lệ."
    )

# Sort: PRUDEX là tiêu chí chính, Net PnL là tie-breaker phụ
sorted_entries = sorted(
    filtered_entries,
    key=lambda x: (x.get("prudex_score", 0.0), x.get("net_pnl", 0)),
    reverse=True
)
top_k = sorted_entries[:K]
```

**DoD**: M8 không bao giờ nạp Champion có `net_pnl <= 0`. Thứ tự bầu chọn do PRUDEX quyết định.

---

#### Task S44-8 — A_Allocator đọc toàn bộ Swarm Audit [AI Engineer]
**File**: `src/strategy/trainers/trainer_a_allocator.py`
**Vùng sửa**: Hàm đọc `audit_files` (dòng ~31)

**Vấn Top hiện tại**: Glob pattern có thể chỉ match 1 file nếu pattern không đúng.

**Sửa thành:**
```python
# Đọc TẤT CẢ audit files của stream này (không chỉ file mới nhất)
import glob as _glob
audit_pattern = os.path.join("models_champion", f"MB_*_{self.stream_name}_win_*_oos_audit.jsonl")
audit_files   = sorted(_glob.glob(audit_pattern))

# Chỉ đọc Champion có net_pnl > 0 (lọc zombie)
valid_audit_files = []
for af in audit_files:
    threshold_file = af.replace("_oos_audit.jsonl", "_threshold.json")
    if os.path.exists(threshold_file):
        with open(threshold_file, "r") as f:
            meta = json.load(f)
        if meta.get("oos_pnl", -1) > 0:
            valid_audit_files.append(af)

logger.info(f"[A_Allocator] Nạp {len(valid_audit_files)}/{len(audit_files)} audit files hợp lệ (net_pnl > 0)")
```

**DoD**: `valid_audit_files` có số lượng file bằng tổng số Champion Swarm active có PnL dương. A_Allocator học được correlation giữa các Champion.

---

#### Task S44-10 — Hot-swap Signal & CONSUME Pipeline [AI Engineer]
**File**: `src/dinhso_engine.py` + Hot-swap trigger logic

**Vấn Top**: Khi có K Champion mới được tạo cùng lúc, file marker `.new_champion_ready` có thể bị ghi/đọc K lần → Race condition, hệ thống reload K lần không cần thiết.

**Giải pháp**:
1. Sau khi toàn bộ Swarm promote xong (tất cả K Champion đã lưu xong), **mới** ghi 1 file marker duy nhất:
   ```python
   # Sau vòng lặp swarm_candidates
   if champions_promoted > 0:
       marker = {"promoted_count": champions_promoted, "timestamp": datetime.now().isoformat()}
       with open(".new_champion_ready", "w") as f:
           json.dump(marker, f)
   ```
2. `dinhso_engine.py` khi nhận signal, đọc TOÀN BỘ Champion hợp lệ từ `models_champion/` (không chỉ 1 file).
3. Tính PRUDEX Score ngay thời điểm save Champion để M8 có dữ liệu tức thì.

**DoD**: Hot-swap chỉ trigger 1 lần duy nhất sau mỗi đợt train. Engine reload đọc đầy đủ cả Swarm.

---

### TẦNG 4 — Data Science Layer (Xuất báo cáo)

---

#### Task S44-9 — Export XAI & DS Artifacts [Data Scientist]
**File**: `src/strategy/trainers/base_stream_trainer.py`
**Vùng sửa**: Bên trong `_save_champion_with_audit()` sau khi model được train xong.

**Giải pháp — 3 file DS xuất thêm cho mỗi Champion:**

```python
# 1. Feature Importance (XAI — Epic E-005)
importance_scores = self.model.get_booster().get_score(importance_type='gain')
xai_path = champion_path.replace(".json", "_xai_importance.json")
with open(xai_path, "w", encoding="utf-8") as f:
    json.dump({
        "top_features": sorted(importance_scores.items(), key=lambda x: x[1], reverse=True)[:20],
        "importance_type": "gain",
    }, f, indent=2, ensure_ascii=False)

# 2. Calibration Metrics (Brier Score + ECE)
from sklearn.calibration import calibration_curve
brier = np.mean((y_pred_proba - y_true) ** 2)
calib_path = champion_path.replace(".json", "_calibration.json")
with open(calib_path, "w", encoding="utf-8") as f:
    json.dump({"brier_score": round(brier, 4), "model_id": model_id}, f, indent=2)

# 3. Equity Curve (PnL theo ngày từ OOS Audit)
equity_curve = []
running_pnl = 0
for entry in sorted(oos_log, key=lambda x: x.get("date", "")):
    if entry.get("allocated"):
        running_pnl += entry.get("pnl", 0)
        equity_curve.append({"date": entry["date"], "cumulative_pnl": running_pnl})
equity_path = champion_path.replace(".json", "_equity_curve.json")
with open(equity_path, "w", encoding="utf-8") as f:
    json.dump(equity_curve, f, indent=2, ensure_ascii=False)
```

**Sau khi toàn bộ Swarm promote xong — 1 file tổng hợp:**
```python
# Swarm Correlation Matrix
swarm_corr_path = "models_champion/swarm_correlation_matrix.json"
# ... tính Pearson Corr giữa OOS prediction vectors của các Champion
```

**DoD**: Mỗi Champion file có thêm 3 file vệ tinh: `_xai_importance.json`, `_calibration.json`, `_equity_curve.json`. Tồn tại file `swarm_correlation_matrix.json` sau mỗi đợt train.

---

## 🧪 Tiêu chí nghiệm thu (Definition of Done Sprint)

- [ ] **(S44-0)** `encode_maps` không bị Leakage trong quá trình `_inner_cv`.
- [ ] **(S44-1)** `trial.user_attrs["net_pnl"]` tồn tại trong DB Optuna sau mỗi trial.
- [ ] **(S44-2)** Không có file nào `_win_-xxxx.json` được tạo mới sau lần train tiếp.
- [ ] **(S44-3)** Sau 5 folds, `swarm_candidates` có tối đa `5 * K` phần tử.
- [ ] **(S44-4)** Diversity Filter loại các gene có Pearson Corr > 0.7.
- [ ] **(S44-5)** `models_champion/` có thể chứa nhiều hơn 1 Champion cùng stream sau 1 lần train.
- [ ] **(S44-7)** `get_champions()` không bao giờ trả về Champion có `net_pnl <= 0`.
- [ ] **(S44-8)** `trainer_a_allocator.py` đọc đúng toàn bộ Swarm audit files.
- [ ] **(S44-10)** Hot-swap trigger chỉ 1 lần sau mỗi đợt train Swarm.
- [ ] **(S44-9)** Mỗi Champion mới có file `_xai_importance.json` và `_equity_curve.json`.
- [ ] Unit test: `test_swarm_wfo_multi_champion.py` — assert `len(promoted_champions) >= 1` và `all(c.oos_pnl > 0 for c in promoted_champions)`.

---

## 📊 Thứ tự triển khai Top xuất

```
TẦNG 0 (Hotfix — Không cần train):
  S44-0: Fix encode_maps leakage trong _inner_cv [~30 phút]

TẦNG 1 (Nền tảng — Thay đổi nhỏ, tác dụng ngay):
  S44-2: Fix min_pnl_to_promote = 0 [~5 phút]
  S44-1: Tách net_pnl/fitness_score trong Optuna [~1h]

TẦNG 2 (Swarm Core — Thay đổi kiến trúc lớn):
  S44-3: Thu thập Top-K gene từ mỗi fold [~2h]
  S44-4: Diversity Filter [~1h]
  S44-5: OOS Loop cho toàn bộ Swarm [~2h]

TẦNG 3 (Intelligence — Consume layer):
  S44-7: M8 sort bằng PRUDEX [~30 phút]
  S44-8: A_Allocator multi-audit [~30 phút]
  S44-10: Hot-swap signal fix [~1h]

TẦNG 4 (Data Science — Không blocking):
  S44-9: XAI + Calibration + Equity Curve export [~1h]
```

**Tổng ước tính**: ~9h30 (có thể chạy song song Tầng 3 + Tầng 4)

---

*Ref: [v5-agentic-epics.md](../planning/v5-agentic-epics.md) — E-005 (Debate Swarm & XAI), E-009 (Cross-Stream Portfolio)*
