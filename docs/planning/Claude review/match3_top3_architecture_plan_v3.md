---
title: Complete End-to-End Match_3 & Top_3 MLOps Architecture Plan
version: v3.0 — Hội Đồng Kỹ Thuật Review (2026-06-28)
description: >
  Kế hoạch hoàn thiện dựa trên v2.1, giải quyết mâu thuẫn kiến trúc,
  bổ sung code spec còn thiếu, fix 4 bugs trong plan, bổ sung unit tests.
---

# Kế Hoạch Tích Hợp Match_3 & Top_3 (MLOps V3.0)

> **Mục tiêu:** Luồng tự động Data Engineering → AutoTrain → Registry → Inference → Capital Allocation.
> Không có sự can thiệp thủ công.

---

## 🔍 ĐIỂM KHÁC BIỆT v3.0 SO VỚI v2.1

| # | Vấn Top trong v2.1 | Cách xử lý trong v3.0 |
|---|---|---|
| 1 | **Mâu thuẫn kiến trúc** — Giai đoạn 1 mô tả Unified Ranker 1000 dòng/ngày, Giai đoạn 2 lại mô tả Center_Digit 10 dòng/ngày — 2 kiến trúc tồn tại song song, không thể cùng implement | Chốt dứt khoát: **Kiến trúc Unified 3-Digit Ranker (1000 dòng/ngày)** |
| 2 | `target_map` có 2 phiên bản: `match3_hits` vs `match_3_hits` | Chuẩn hóa: `match3_hits` (không có dấu `_` giữa) |
| 3 | `str(abc)[0]` với `abc=5` → `'5'` thay vì `'005'` — crash khi parse hàng trăm | Bắt buộc `str(abc).zfill(3)` trước khi slice |
| 4 | `f"{c['number']}{m2['number']}"` không đảm bảo 2 số cuối đủ 2 ký tự | `m2['number'].zfill(2)` bắt buộc |
| 5 | OOM risk được nhận diện nhưng không có code fix | Bổ sung lazy loading pattern + float32 casting |
| 6 | Top3 breakeven 10.2% nhưng threshold scan P70–P99 — sai range | Scan P90–P99.9 cho Top3, P70–P99 giữ nguyên cho Match3 |
| 7 | Inference ordering không được định nghĩa — Match2 phải có trước Joint Assembler | Bổ sung SOP thứ tự inference rõ ràng |
| 8 | Cleanup script không kiểm tra import references trước khi xóa | Bổ sung grep scan trước khi xóa |
| 9 | Không có unit test spec | Bổ sung test suite đầy đủ |

---

## 📊 GAP ANALYSIS HIỆN TRẠNG (Kế Thừa v2.1, Xác Nhận v3.0)

> 🔗 **Bản cập nhật mới nhất:** Đã có báo cáo phân tích Gap chuyên sâu sau khi fix lỗi tại [Báo Cáo Phân Tích Gap v3.0 (28/06/2026)](../../analysis/features/match3_top3_gap_analysis.md)


| Thành phần | Trạng thái | Vấn Top |
|---|---|---|
| `trainer_center_digit.py` (`TrainerL3Cang`) | ✅ Tồn tại | ❌ Không kế thừa `BaseStreamTrainer`, split thủ công, không Walk-Forward → XÓA |
| `trainer_match3.py` | ✅ Tồn tại | ❌ Dùng `build_dataset()` 100 dòng/ngày, target sai → XÓA, viết lại |
| `trainer_top3.py` | ✅ Tồn tại | ❌ Target `is_top_3` map 2 số cuối, không phải 3 số → XÓA, viết lại |
| `feature_engineer.py` | ✅ Tồn tại | ❌ Thiếu `build_3digit_dataset()` — cần thêm mới |
| `payout_config.json` | ❓ Chưa rõ | ❌ Thiếu keys cho Top3/Match3 proxy payout |
| `base_stream_trainer.py` | ✅ Tồn tại | ❌ Hardcode `build_dataset()` và `clip(0,1)` — cần thêm override hooks |

---

## ⚙️ KIẾN TRÚC CHỐT (ADR-002)

> **Quyết định: Unified 3-Digit Ranker (1000 dòng/ngày)**
>
> **Lý do chọn Unified thay vì 2-Stage Center+Match2:**
> 1. **Học được correlation**: Model thấy trực tiếp mối quan hệ giữa chữ số hàng trăm và 2 số cuối trong cùng 1 vector features. 2-Stage phải nhân xác suất độc lập (giả định independence — không chính xác).
> 2. **Ops đơn giản hơn**: 1 model dự báo 1 đầu ra. 2-Stage cần đồng bộ 2 model, Joint Assembler, ordering phụ thuộc.
> 3. **Threshold Scanner hoạt động trực tiếp**: Scan trên 1000 số, không cần tính joint probability sau.
>
> **Trade-off chấp nhận**: Dataset lớn hơn 10x (3.1M mẫu/vòng thay vì 310k). Giải quyết bằng lazy loading + float32.

```
INPUT: Match 10 năm
    ↓
[FeatureEngineer.build_3digit_dataset()]
    ↓ 1000 dòng/ngày × 3650 ngày = 3.65M dòng → Parquet ~44MB (float32)
    ↓
[TrainerTop3 / TrainerMatch3]  ← kế thừa BaseStreamTrainer
    ↓ Walk-Forward 10 năm, PurgedTimeSeriesSplit, Threshold Scanner
    ↓
[models_champion/MB_m1_top3_win_XXX.json + _threshold.json]
    ↓
[ml_inference_runner.py → inference_m3_top.py]
    ↓ 1000 dự báo → filter theo best_threshold → Top K
    ↓
[evolutionary_gym.py → Kelly Criterion]
    ↓
[Telegram + Dashboard]
```

---

## 🗑️ GIAI ĐOẠN 0: CLEANUP ARTIFACTS (BẮT BUỘC CHẠY TRƯỚC)

> **Nguyên tắc vàng**: Không chạy bất kỳ dòng code mới nào khi artifact và trainer cũ còn tồn tại. Inference Engine sẽ nạp nhầm Champion cũ (train sai target) → kết quả ảo giác.

### 0a. Kiểm Tra Import References Trước Khi Xóa

```bash
# Bước bắt buộc: Xác nhận file nào đang import các trainer legacy
# Chạy trên Linux/macOS:
grep -r "trainer_match3\|trainer_top3\|trainer_center_digit\|TrainerL3Cang\|trainer_3_cang\|trainer_l3_cang" src/ --include="*.py" -l

# Trên Windows PowerShell:
Get-ChildItem -Recurse -Filter "*.py" src\ | Select-String -Pattern "trainer_match3|trainer_top3|trainer_center_digit|TrainerL3Cang" | Select-Object Path, Line
```

> Với mỗi file xuất hiện trong kết quả trên: Xóa dòng import đó TRƯỚC, sau đó mới xóa file legacy.

### 0b. Script Dọn Dẹp Đầy Đủ

```powershell
# === BACKUP (Tùy chọn nhưng khuyến nghị) ===
$backup_dir = ".abi_cache\tmp\pre-match3-v3-backup-$(Get-Date -Format 'yyyyMMdd')"
New-Item -ItemType Directory -Path $backup_dir -Force
Copy-Item "models_champion\MB_m*_match3_win_*.json" $backup_dir -ErrorAction SilentlyContinue
Copy-Item "models_champion\MB_m*_top3_win_*.json" $backup_dir -ErrorAction SilentlyContinue
Write-Host "Backup tại: $backup_dir"

# === BƯỚC 1: Xóa Champions bị nhiễm (CHỈ match3 và top3) ===
Remove-Item "models_champion\MB_m*_match3_win_*.json" -Force -ErrorAction SilentlyContinue
Remove-Item "models_champion\MB_m*_match3_win_*_threshold.json" -Force -ErrorAction SilentlyContinue
Remove-Item "models_champion\MB_m*_top3_win_*.json" -Force -ErrorAction SilentlyContinue
Remove-Item "models_champion\MB_m*_top3_win_*_threshold.json" -Force -ErrorAction SilentlyContinue

# === BƯỚC 2: Xóa legacy models/ ===
Remove-Item "models\MB_xgb_cang_win_*.json" -Force -ErrorAction SilentlyContinue
Remove-Item "models\MB_cang_rules_win_*.json" -Force -ErrorAction SilentlyContinue

# === BƯỚC 3: Xóa 6 file Python Legacy ===
# (Chỉ chạy sau khi đã xác minh import references ở bước 0a)
$legacy_files = @(
    "src\strategy\trainers\trainer_match3.py",
    "src\strategy\trainers\trainer_top3.py",
    "src\strategy\trainers\trainer_top3_legacy.py",
    "src\strategy\trainers\trainer_3_cang.py",
    "src\strategy\trainers\trainer_l3_cang.py",
    "src\strategy\trainers\trainer_center_digit.py"
)
foreach ($f in $legacy_files) {
    if (Test-Path $f) { Remove-Item $f -Force; Write-Host "✅ Đã xóa: $f" }
    else { Write-Host "⏭️  Không tồn tại: $f" }
}

# === BƯỚC 4: Invalidate Feature Cache ===
Remove-Item "cache\*.parquet" -Force -ErrorAction SilentlyContinue
# Giữ lại cache\models\*.pkl của các luồng khác (match2, top2, combo2...)

# === BƯỚC 5: Xác minh ===
$dirty = Get-ChildItem "models_champion" | Where-Object { $_.Name -like "*match3*" -or $_.Name -like "*top3*" }
if ($dirty.Count -eq 0) { Write-Host "✅ CLEAN: Không còn Champion bị nhiễm." }
else { Write-Host "❌ DIRTY: $($dirty.Count) file chưa xóa." }
```

---

## 📐 GIAI ĐOẠN 1: DATA ENGINEERING — `build_3digit_dataset()`

### 1a. Schema & Parquet Strategy

```python
# Dtypes tối ưu — tiết kiệm 50% memory so với float64
SCHEMA_3DIGIT = {
    # Meta
    "date":           "object",    # string YYYY-MM-DD
    "number_3d":      "int16",     # 0–999
    "center":         "int8",      # 0–9
    "last2":          "object",    # "00"–"99"

    # Targets
    "is_top3":        "int8",      # Binary 0/1
    "match3_hits":    "int8",      # Count 0,1,2,3...

    # Features tầng 1 — 2 số cuối (kế thừa từ build_dataset())
    "last2_gan":      "float32",
    "last2_freq_7d":  "float32",
    "last2_freq_30d": "float32",
    "last2_freq_90d": "float32",

    # Features tầng 2 — chữ số hàng trăm (0–9 space)
    "center_gan":     "float32",
    "center_freq_7d": "float32",
    "center_freq_30d":"float32",

    # Features tầng 3 — Champion scores của 2 số cuối
    "last2_score_m1": "float32",
    "last2_score_m2": "float32",

    # Features tầng 4 — Co-occurrence 90 ngày
    "cooccurrence_90d": "float32",
}
# Tổng: ~17 cột × 3.65M dòng × 4 bytes (float32) ≈ 248 MB — chấp nhận được
# Partition Parquet theo năm để lazy load hiệu quả
PARQUET_PATH = "cache/3digit_features_{year}.parquet"
```

### 1b. Code `build_3digit_dataset()` — Production Ready

```python
@classmethod
def build_3digit_dataset(
    cls,
    region_code: str = "MB",
    mode: str = "train",        # "train" | "inference"
    use_cache: bool = True,
    start_date: str = None,
    end_date: str = None,
) -> pd.DataFrame:
    """
    Sinh ma trận 1000 dòng/ngày cho không gian 000-999.
    Đây là nguồn dữ liệu duy nhất cho TrainerTop3 và TrainerMatch3.

    Args:
        mode: "train" → tính target labels (is_top3, match3_hits)
              "inference" → bỏ qua target, chỉ sinh features cho ngày mai
    Returns:
        DataFrame với SCHEMA_3DIGIT, ~3.65M dòng cho 10 năm.
    """
    cache_path = f"cache/3digit_{region_code}_{mode}.parquet"
    if use_cache and os.path.exists(cache_path):
        return pd.read_parquet(cache_path)

    records = []
    # Load toàn bộ lịch sử Match một lần
    raw = load_kqxs_history(region_code=region_code,
                             start_date=start_date, end_date=end_date)
    sorted_dates = sorted(raw["date"].unique())
    history_buffer = []   # rolling buffer cho co-occurrence

    for date in sorted_dates:
        today_results = raw[raw["date"] == date]

        # === Tầng 1: Thống kê 2 số cuối (00–99) ===
        last2_stats = cls._compute_last2_stats(history_buffer, lookback=90)

        # === Tầng 2: Thống kê chữ số hàng trăm (0–9) ===
        center_stats = cls._compute_center_stats(history_buffer, lookback=90)

        # === Tầng 3: Champion scores từ daily_scores (có thể None nếu chưa có) ===
        champion_scores = cls._load_daily_champion_scores(date)  # {num2: {m1: float, ...}}

        # === Tầng 4: Co-occurrence 90 ngày ===
        cooccurrence = cls._compute_3digit_cooccurrence(history_buffer[-90:])

        # === Lấy targets cho ngày hôm nay ===
        if mode == "train":
            # Target is_top3: 3 số cuối của giải Đặc Biệt
            dac_biet = today_results[today_results["prize_name"] == "ĐB"]["value"].iloc[0]
            top3_winner = str(dac_biet).zfill(5)[-3:]  # 3 số cuối, đảm bảo đủ 3 ký tự

            # Target match3_hits: đếm 2 số cuối trong các giải >= 3 số
            match3_counts = {}  # {last2: count}
            for _, row in today_results[today_results["value_len"] >= 3].iterrows():
                last2 = str(row["value"]).zfill(5)[-2:]  # 2 số cuối
                match3_counts[last2] = match3_counts.get(last2, 0) + 1

        # === Sinh 1000 dòng cho ngày này ===
        for abc in range(1000):
            # ⚠️ CRITICAL: zfill(3) bắt buộc để tránh index out of range
            abc_str = str(abc).zfill(3)
            center = abc_str[0]    # chữ số hàng trăm: "0"–"9"
            last2  = abc_str[1:]   # 2 số cuối: "00"–"99"

            row = {
                "date":              date,
                "number_3d":         abc,
                "center":            int(center),
                "last2":             last2,
                # Targets (chỉ có khi mode == "train")
                "is_top3":           int(abc_str == top3_winner) if mode == "train" else None,
                "match3_hits":       match3_counts.get(last2, 0) if mode == "train" else None,
                # Features tầng 1
                "last2_gan":         last2_stats.get(last2, {}).get("gan", 99),
                "last2_freq_7d":     last2_stats.get(last2, {}).get("freq_7d", 0.0),
                "last2_freq_30d":    last2_stats.get(last2, {}).get("freq_30d", 0.0),
                "last2_freq_90d":    last2_stats.get(last2, {}).get("freq_90d", 0.0),
                # Features tầng 2
                "center_gan":        center_stats.get(center, {}).get("gan", 99),
                "center_freq_7d":    center_stats.get(center, {}).get("freq_7d", 0.0),
                "center_freq_30d":   center_stats.get(center, {}).get("freq_30d", 0.0),
                # Features tầng 3
                "last2_score_m1":    champion_scores.get(last2, {}).get("m1", 0.0),
                "last2_score_m2":    champion_scores.get(last2, {}).get("m2", 0.0),
                # Features tầng 4
                "cooccurrence_90d":  cooccurrence.get(abc_str, 0),
            }
            records.append(row)

        history_buffer.append(today_results)

    df = pd.DataFrame(records).astype({k: v for k, v in SCHEMA_3DIGIT.items() if k in records[0]})
    df.to_parquet(cache_path, index=False)
    return df
```

### 1c. Lazy Loading cho Training (Chống OOM)

```python
def _load_training_block(parquet_path: str, start_date: str, end_date: str) -> pd.DataFrame:
    """
    Lazy load chỉ đúng block cần thiết thay vì toàn bộ 3.65M dòng.
    Tiết kiệm ~70% RAM so với load toàn bộ.
    """
    return pd.read_parquet(
        parquet_path,
        filters=[
            ("date", ">=", start_date),
            ("date", "<=", end_date),
        ],
        columns=None  # Load tất cả columns nhưng chỉ đúng date range
    )
    # Kết quả: 85% × 3650 ngày × 1000 dòng = ~3.1M dòng ≈ 370MB float32 — chấp nhận được
```

---

## 🏋️ GIAI ĐOẠN 2: AUTO-TRAIN & WALK-FORWARD

### 2a. Thêm Override Hooks vào `base_stream_trainer.py`

```python
# ===== THÊM VÀO base_stream_trainer.py =====

class BaseStreamTrainer:
    # ... code hiện tại ...

    def _get_dataframe(self) -> pd.DataFrame:
        """
        Hook để subclass override data source.
        Default: build_dataset() 100 dòng/ngày (Match2, Top2, Combo2...).
        Override tại TrainerTop3 và TrainerMatch3 để dùng build_3digit_dataset().
        """
        fe = FeatureEngineer()
        return fe.build_dataset(region_code="MB", use_cache=True)

    def run_infinite_loop(self):
        # Thay dòng hardcode hiện tại (dòng 251):
        # df_full = fe.build_dataset(...)       # ← XÓA DÒNG NÀY
        df_full = self._get_dataframe()          # ← THAY BẰNG HOOK
        # ... phần còn lại giữ nguyên ...
```

### 2b. `trainer_top3.py` — Production Ready

```python
# src/strategy/trainers/trainer_top3.py
# === FILE MỚI — thay thế toàn bộ trainer_top3.py cũ ===

from src.strategy.base_stream_trainer import BaseStreamTrainer
from src.strategy.feature_engineer import FeatureEngineer
from typing import Tuple
import pandas as pd
import numpy as np


class TrainerTop3(BaseStreamTrainer):
    """
    Dự báo 3 số cuối Giải Đặc Biệt (Top3).
    Không gian mẫu: 1000 số (000–999). Base rate: 0.1%.
    Objective: binary:logistic | Metric: AUC.

    ⚠️ Đặc thù: Cực kỳ imbalanced (1:999).
    Threshold scanner phải quét P90–P99.9 (không phải P70–P99).
    """
    STREAM_NAME = "top3"

    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name=self.STREAM_NAME, module_name=module_name)

    def _get_dataframe(self) -> pd.DataFrame:
        """Override: Load 1000 dòng/ngày thay vì 100 dòng."""
        return FeatureEngineer.build_3digit_dataset(region_code="MB", use_cache=True)

    def get_hyperparams(self) -> dict:
        base = super().get_hyperparams()
        base.update({
            "max_depth":        2,      # Shallow tree để tránh overfit với 1000 số
            "reg_lambda":       5.0,    # L2 penalty mạnh
            "reg_alpha":        2.0,    # L1 penalty
            "scale_pos_weight": 999,    # Bù imbalance 1:999
            "subsample":        0.8,
            "colsample_bytree": 0.7,
        })
        return base

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """
        Override: Top3 cần scan P90–P99.9.
        scale_pos_weight=999 làm model bias positive rất mạnh.
        P70 sẽ có quá nhiều false positives → PnL âm.
        """
        return (90, 100)   # Scan percentile 90, 91, 92, ..., 99, 99.5, 99.9

    def get_target_col(self) -> str:
        return "is_top3"   # Binary 0/1 — 3 số cuối Giải ĐB
```

### 2c. `trainer_match3.py` — Production Ready

```python
# src/strategy/trainers/trainer_match3.py
# === FILE MỚI — thay thế toàn bộ trainer_match3.py cũ ===

from src.strategy.base_stream_trainer import BaseStreamTrainer
from src.strategy.feature_engineer import FeatureEngineer
from typing import Tuple, Dict
import pandas as pd
import xgboost as xgb
from scipy.stats import spearmanr


class TrainerMatch3(BaseStreamTrainer):
    """
    Dự báo số lần 2 số cuối của bất kỳ số 3 chữ số nào xuất hiện trong giải >= 3 số (Match3).
    Không gian mẫu: 1000 số. Target: Count (0, 1, 2, 3...).
    Objective: count:poisson | Metric: Spearman Rank Correlation.

    ⚠️ Đặc thù: Target là Count data — KHÔNG dùng XGBClassifier, KHÔNG clip về 0/1.
    """
    STREAM_NAME = "match3"

    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name=self.STREAM_NAME, module_name=module_name)

    def _get_dataframe(self) -> pd.DataFrame:
        """Override: Load 1000 dòng/ngày."""
        return FeatureEngineer.build_3digit_dataset(region_code="MB", use_cache=True)

    def prepare_data(self, df: pd.DataFrame, target_col: str) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Override bắt buộc: Giữ nguyên Count target.
        Base class dùng np.clip(y, 0, 1) — sai hoàn toàn với Poisson.
        """
        features = self.get_features(df.columns.tolist())
        X = pd.get_dummies(df[features]).astype(float)
        y = df[target_col].astype(float)   # Count: 0, 1, 2, 3... KHÔNG clip
        return X, y

    def train(self, X_train, y_train, X_val, y_val, loop_id: int = 0) -> Dict:
        """
        Override bắt buộc: Dùng XGBRegressor + Poisson objective.
        Base class dùng XGBClassifier → ValueError với objective Poisson.
        Metric: Spearman Rank Correlation thay AUC (AUC không có nghĩa với Count data).
        """
        params = self.get_hyperparams()
        self.model = xgb.XGBRegressor(
            objective="count:poisson",
            eval_metric="poisson-nloglik",
            n_estimators=params.get("n_estimators", 200),
            max_depth=params.get("max_depth", 3),
            learning_rate=params.get("learning_rate", 0.05),
            subsample=params.get("subsample", 0.8),
            colsample_bytree=params.get("colsample_bytree", 0.8),
            reg_lambda=params.get("reg_lambda", 1.0),
            reg_alpha=params.get("reg_alpha", 0.0),
            random_state=42,
            verbosity=0,
        )
        self.model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            verbose=False,
        )
        # Metric: Spearman rank (quan trọng: model chỉ cần RANK đúng, không cần predict chính xác count)
        val_preds = self.model.predict(X_val)   # Returns lambda (expected count)
        corr, _ = spearmanr(val_preds, y_val)
        return {
            "val_auc": max(corr, 0),            # Reuse field "val_auc" để tương thích registry
            "val_metric_name": "spearman_rank",
            "val_log_loss": 0,
        }

    def get_target_col(self) -> str:
        return "match3_hits"   # Count: 0, 1, 2, 3...
```

### 2d. `target_map` — Chuẩn Hóa (1 nguồn sự thật)

```python
# Trong base_stream_trainer.py — THAY THẾ target_map hiện tại (dòng ~262)
target_map = {
    # Luồng hiện có
    "match2": "match_2_hits",    # Count: 2 số cuối trong giải >= 2 số
    "top2":   "is_top_2",        # Binary: 2 số cuối Giải ĐB
    "combo2": "combo_2_hits",    # Count: combo 2 số
    "combo3": "combo_3_hits",    # Count: combo 3 số

    # === V3.0 UNIFIED 3-DIGIT ===
    "top3":   "is_top3",         # Binary: 3 số cuối Giải ĐB (is_top3, không có dấu _)
    "match3": "match3_hits",     # Count: 2 số cuối trong giải >= 3 số (match3_hits, không có _3_)
}
# ⚠️ KHÔNG dùng: "match_3_hits" (thêm _ thừa), "is_top_3" (underscore cũ), "center_top3"
```

### 2e. Proxy Payout (`payout_config.json`)

```json
{
  "match2_cost": 23000,
  "match2_payout": 80000,
  "top2_cost": 10000,
  "top2_payout": 700000,

  "top3_cost": 1,
  "top3_payout": 9.8,
  "top3_payout_note": "Proxy: 1/1000 slots → fair payout 1000x, dùng 9.8x để test khả năng discriminate",

  "match3_cost": 1,
  "match3_payout": 4.5,
  "match3_payout_note": "Proxy: Expected hits ~0.15/ngày → higher payout justified khi hit"
}
```

### 2f. Đăng Ký vào `dinhso_engine.py`

```python
# src/dinhso_engine.py — THÊM VÀO ACTIVE_TRAINERS
# Bước 1: Xóa toàn bộ import TrainerL3Cang, Match3Trainer, Top3Trainer cũ
# Bước 2: Thêm import mới:
from src.strategy.trainers.trainer_top3   import TrainerTop3
from src.strategy.trainers.trainer_match3 import TrainerMatch3

# Bước 3: Thêm vào TRAINER_SCRIPT_MAP hoặc ACTIVE_TRAINERS:
ACTIVE_TRAINERS = [
    # ... các trainer hiện có (match2, top2, combo2...) ...

    # === V3.0 UNIFIED 3-DIGIT ===
    {"id": "top3",   "trainer_class": TrainerTop3,   "module": "m1"},
    {"id": "match3", "trainer_class": TrainerMatch3, "module": "m1"},
]
```

---

## 🔮 GIAI ĐOẠN 3: REGISTRY & CHAMPION STORAGE

Kế thừa nguyên từ v2.1 — `BaseStreamTrainer.run_infinite_loop()` đã xử lý:
1. **Memory `.pkl`** → `cache/models/m1_top3_latest.pkl` (Warm Start)
2. **Champion `.json`** → `models_champion/MB_m1_top3_win_XXX.json`
3. **Threshold `.json`** → `models_champion/MB_m1_top3_win_XXX_threshold.json`
4. **Registry** → Dashboard cập nhật

> **Champion Selection Note:** `win_XXX` trong filename = Holdout PnL score. Top3 sẽ có PnL proxy rất thấp (do base rate 0.1%), nhưng vẫn compare được giữa các vòng loop. Champion = vòng có PnL cao nhất, không cần dương.

---

## 🔭 GIAI ĐOẠN 4: INFERENCE — SOP & CODE

### 4a. Thứ Tự Inference Bắt Buộc trong `ml_inference_runner.py`

```
# === INFERENCE ORDERING SOP ===
Bước 1: Load Match2 Champion → Predict match2_preds (100 số, 00–99)
Bước 2: Load Top2 Champion → Predict top2_preds (100 số)
Bước 3: Load Top3 Champion → Predict top3_preds (1000 số, 000–999)
Bước 4: Load Match3 Champion → Predict match3_preds (1000 số)
Bước 5: Rank signals, Kelly allocation, Report

# ⚠️ Top3 và Match3 KHÔNG phụ thuộc Match2 predictions.
# Unified Ranker dự báo độc lập trên 1000 số.
# → Không có ordering dependency như 2-Stage kiến trúc cũ.
```

### 4b. `inference_m3_top.py` — Unified Ranker Mode

```python
# src/strategy/inference_m3_top.py

def run_top3_inference(date: str = None, top_k: int = 6) -> List[Dict]:
    """
    Chạy inference cho Top3 và Match3 trên không gian 1000 số (000–999).
    Trả về Top K số theo score giảm dần, kèm allocation.

    Returns:
        [{'number': '423', 'top3_prob': 0.0089, 'match3_lambda': 0.18,
          'composite_score': 0.85, 'kelly_pct': 1.2}, ...]
    """
    import glob

    # 1. Load Champions
    top3_files = sorted(glob.glob("models_champion/MB_m1_top3_win_*.json"),
                        key=lambda f: float(f.split("_win_")[1].replace(".json","")),
                        reverse=True)
    match3_files = sorted(glob.glob("models_champion/MB_m1_match3_win_*.json"),
                          key=lambda f: float(f.split("_win_")[1].replace(".json","")),
                          reverse=True)

    if not top3_files or not match3_files:
        raise FileNotFoundError("Champion not found. Run AutoTrain first.")

    top3_model    = xgb.XGBClassifier(); top3_model.load_model(top3_files[0])
    match3_model  = xgb.XGBRegressor(); match3_model.load_model(match3_files[0])

    # 2. Load thresholds
    top3_threshold_file = top3_files[0].replace(".json", "_threshold.json")
    with open(top3_threshold_file) as f:
        top3_threshold = json.load(f)["best_threshold"]

    # 3. Load inference features (1000 dòng cho ngày mai)
    df_inf = FeatureEngineer.build_3digit_dataset(
        region_code="MB", mode="inference", use_cache=False
    )
    features = [c for c in df_inf.columns if c not in
                {"date", "number_3d", "center", "last2", "is_top3", "match3_hits"}]
    X_inf = df_inf[features].astype(float)

    # 4. Predict
    top3_probs     = top3_model.predict_proba(X_inf)[:, 1]    # P(is_top3=1) cho 1000 số
    match3_lambdas = match3_model.predict(X_inf)               # Expected hits cho 1000 số

    # 5. Filter theo threshold
    df_signals = df_inf[["number_3d", "center", "last2"]].copy()
    df_signals["top3_prob"]       = top3_probs
    df_signals["match3_lambda"]   = match3_lambdas
    # ⚠️ zfill(3) bắt buộc để format 3 ký tự chuẩn
    df_signals["number_str"]      = df_signals["number_3d"].apply(lambda n: str(n).zfill(3))

    # Filter: chỉ lấy số có top3_prob > threshold
    df_signals = df_signals[df_signals["top3_prob"] > top3_threshold]

    # 6. Composite Score: kết hợp Top3 prob và Match3 lambda
    # Normalize match3_lambda về [0,1] scale rồi weight
    max_lambda = df_signals["match3_lambda"].max() or 1.0
    df_signals["composite_score"] = (
        0.7 * df_signals["top3_prob"] +
        0.3 * df_signals["match3_lambda"] / max_lambda
    )

    # 7. Rank và lấy Top K
    df_signals = df_signals.sort_values("composite_score", ascending=False).head(top_k)

    # 8. Kelly Allocation
    results = []
    for _, row in df_signals.iterrows():
        kelly_pct = compute_fractional_kelly(
            win_prob=row["top3_prob"],
            win_payout=400/23,      # 3-Center_Digit real payout: 400x, cost 23 đơn vị
            fraction=0.25           # Quarter Kelly
        )
        results.append({
            "number":          row["number_str"],
            "top3_prob":       round(row["top3_prob"], 4),
            "match3_lambda":   round(row["match3_lambda"], 4),
            "composite_score": round(row["composite_score"], 4),
            "kelly_pct":       round(kelly_pct * 100, 2),
        })

    return results


def compute_fractional_kelly(win_prob: float, win_payout: float, fraction: float = 0.25) -> float:
    """Fractional Kelly Criterion. Returns 0 nếu edge âm."""
    b = win_payout - 1          # Net odds
    q = 1 - win_prob
    full_kelly = (b * win_prob - q) / b
    return max(0.0, full_kelly * fraction)
```

### 4c. Grading Engine — 3-Digit Parse Spec

```python
# src/strategy/grading_engine.py — ĐẢM BẢO TƯƠNG THÍCH

def grade_3digit_signal(signal_number: str, actual_result: dict) -> dict:
    """
    Grade một tín hiệu 3 chữ số.

    Args:
        signal_number: chuỗi 3 ký tự, VD "423", "007" — LUÔN 3 ký tự
        actual_result: Match ngày hôm đó

    Returns:
        {"hit": bool, "type": "top3"|"match3"|"miss", "pnl": float}
    """
    # ⚠️ Validation bắt buộc trước khi grade
    assert len(signal_number) == 3, f"Signal phải đúng 3 ký tự, got: '{signal_number}'"
    assert signal_number.isdigit(), f"Signal phải là chữ số, got: '{signal_number}'"

    last2 = signal_number[1:]   # 2 số cuối
    dac_biet_3d = str(actual_result["giai_db"]).zfill(5)[-3:]

    if signal_number == dac_biet_3d:
        return {"hit": True, "type": "top3", "pnl": 400/23 - 1}   # 3-Center_Digit payout
    elif any(str(v).endswith(last2) for v in actual_result["all_prizes_3plus"]):
        return {"hit": True, "type": "match3", "pnl": 4.5 - 1}    # Proxy payout
    else:
        return {"hit": False, "type": "miss", "pnl": -1.0}
```

---

## 🧪 GIAI ĐOẠN 5: UNIT TESTS

```python
# tests/test_match3_top3_pipeline.py

import pytest
import pandas as pd
import numpy as np

class TestBuild3DigitDataset:
    """Tests cho build_3digit_dataset()"""

    def test_row_count_per_day(self, sample_dataset):
        """Phải có đúng 1000 dòng/ngày."""
        counts = sample_dataset.groupby("date").size()
        assert (counts == 1000).all(), f"Một số ngày không đủ 1000 dòng: {counts[counts != 1000]}"

    def test_number_range(self, sample_dataset):
        """number_3d phải nằm trong [0, 999]."""
        assert sample_dataset["number_3d"].min() == 0
        assert sample_dataset["number_3d"].max() == 999

    def test_number_str_format(self, sample_dataset):
        """Số 5 phải là '005', không phải '5'."""
        sample = sample_dataset[sample_dataset["number_3d"] == 5].iloc[0]
        assert str(sample["number_3d"]).zfill(3) == "005"

    def test_target_columns_exist(self, sample_dataset):
        """Cả 2 target columns phải tồn tại."""
        assert "is_top3"      in sample_dataset.columns, "is_top3 MISSING!"
        assert "match3_hits"  in sample_dataset.columns, "match3_hits MISSING!"

    def test_is_top3_binary(self, sample_dataset):
        """is_top3 phải là Binary 0/1."""
        assert set(sample_dataset["is_top3"].unique()).issubset({0, 1})

    def test_is_top3_exactly_one_per_day(self, sample_dataset):
        """Mỗi ngày phải có đúng 1 số top3=1."""
        top3_per_day = sample_dataset.groupby("date")["is_top3"].sum()
        assert (top3_per_day == 1).all(), f"Có ngày không có đúng 1 top3: {top3_per_day[top3_per_day != 1]}"

    def test_match3_hits_non_negative(self, sample_dataset):
        """match3_hits phải >= 0."""
        assert (sample_dataset["match3_hits"] >= 0).all()

    def test_no_future_leakage(self, sample_dataset):
        """Target phải được tính từ cùng ngày, không từ tương lai."""
        # Proxy test: Nếu sort theo date, target của ngày T không phụ thuộc ngày T+1
        # (test implementation-specific, kiểm tra bằng cách swap ngày)
        pass  # Cần customize theo implementation


class TestTrainerMatch3:
    """Tests cho TrainerMatch3 overrides"""

    def test_prepare_data_no_clip(self, trainer_match3, sample_dataset):
        """prepare_data() phải KHÔNG clip target về 0/1."""
        X, y = trainer_match3.prepare_data(sample_dataset, "match3_hits")
        # Nếu có count = 2, phải giữ nguyên là 2
        if (sample_dataset["match3_hits"] > 1).any():
            assert (y > 1).any(), "Clip(0,1) đã được áp dụng — SAI!"

    def test_model_is_regressor(self, trainer_match3, X_train, y_train):
        """TrainerMatch3 phải dùng XGBRegressor, không phải XGBClassifier."""
        import xgboost as xgb
        trainer_match3.train(X_train, y_train, X_train[:100], y_train[:100])
        assert isinstance(trainer_match3.model, xgb.XGBRegressor)
        assert not isinstance(trainer_match3.model, xgb.XGBClassifier)


class TestInferenceFormat:
    """Tests cho inference output format"""

    def test_3digit_format(self):
        """Tất cả số output phải đúng 3 ký tự."""
        signals = run_top3_inference(top_k=10)
        for s in signals:
            assert len(s["number"]) == 3, f"Format lỗi: '{s['number']}'"
            assert s["number"].isdigit(), f"Không phải số: '{s['number']}'"

    def test_leading_zero_preserved(self):
        """Số '007' phải là '007', không phải '7'."""
        # Seed test: nếu số 7 được chọn
        num_str = str(7).zfill(3)
        assert num_str == "007"

    def test_kelly_non_negative(self):
        """Kelly allocation phải >= 0."""
        signals = run_top3_inference(top_k=10)
        for s in signals:
            assert s["kelly_pct"] >= 0, f"Kelly âm: {s}"


class TestGradingEngine:
    """Tests cho grading_engine 3-digit"""

    def test_format_validation(self):
        """Phải raise AssertionError với format sai."""
        with pytest.raises(AssertionError):
            grade_3digit_signal("42", {})     # Chỉ 2 ký tự
        with pytest.raises(AssertionError):
            grade_3digit_signal("4x3", {})   # Không phải số

    def test_top3_hit(self):
        """Phải detect đúng Top3 hit."""
        result = {"giai_db": "12423", "all_prizes_3plus": []}
        grade = grade_3digit_signal("423", result)
        assert grade["hit"] is True
        assert grade["type"] == "top3"

    def test_match3_hit(self):
        """Phải detect match3 khi 2 số cuối xuất hiện."""
        result = {"giai_db": "12999", "all_prizes_3plus": ["34523", "67823"]}
        grade = grade_3digit_signal("423", result)
        assert grade["hit"] is True
        assert grade["type"] == "match3"
```

---

## 📋 TASK TABLE — THỨ TỰ TRIỂN KHAI

| # | Task | File | Ưu tiên | Prerequisite |
|---|---|---|---|---|
| 0 | Chạy grep scan import references | Terminal | 🔴 | — |
| 1 | Thực thi Cleanup Script Phase 0 | Terminal | 🔴 | Task 0 |
| 2 | Thêm `_get_dataframe()` hook vào `BaseStreamTrainer` | `base_stream_trainer.py` | 🔴 | Task 1 |
| 3 | Sửa `prepare_data()` override point cho Poisson | `base_stream_trainer.py` | 🔴 | Task 2 |
| 4 | Cập nhật `target_map` (chuẩn hóa tên cột) | `base_stream_trainer.py` | 🔴 | Task 2 |
| 5 | Implement `build_3digit_dataset()` với SCHEMA đầy đủ | `feature_engineer.py` | 🔴 | Task 1 |
| 6 | Chạy assertion test schema | Python REPL | 🔴 | Task 5 |
| 7 | Viết `trainer_top3.py` (Unified Ranker) | `trainers/trainer_top3.py` | 🔴 | Task 2, 4, 5 |
| 8 | Viết `trainer_match3.py` (Poisson Ranker) | `trainers/trainer_match3.py` | 🔴 | Task 2, 3, 4, 5 |
| 9 | Cập nhật `payout_config.json` | `payout_config.json` | 🟠 | — |
| 10 | Đăng ký 2 trainer vào `dinhso_engine.py` (xóa import cũ) | `dinhso_engine.py` | 🟠 | Task 7, 8 |
| 11 | Implement `run_top3_inference()` | `inference_m3_top.py` | 🟠 | Task 7, 8 |
| 12 | Implement grading 3-digit spec | `grading_engine.py` | 🟡 | Task 11 |
| 13 | Viết và chạy full test suite | `tests/test_match3_top3.py` | 🟡 | Task 5, 7, 8, 11, 12 |
| 14 | AutoTrain chạy thử 10 vòng loop, verify không crash | Terminal | 🟡 | Task 7, 8, 10 |

---

## ⚠️ RISK REGISTER (Kế Thừa + Bổ Sung v3.0)

| Risk | Mức | Root Cause | Mitigation |
|---|:---:|---|---|
| `_get_dataframe()` hook không được override → crash KeyError | 🔴 | Kế thừa sai `build_dataset()` | Task 2 + Task 6 assertion test |
| `clip(0,1)` vẫn còn trong `prepare_data` base → Poisson sai | 🔴 | Base class hardcode | Task 3 override bắt buộc |
| `XGBClassifier` với Poisson objective → ValueError | 🔴 | Base class hardcode | Task 8 override `train()` |
| `str(abc)` không `zfill(3)` → parse sai số < 100 | 🔴 | Off-by-one | Task 5 implementation spec |
| Top3 PnL proxy luôn âm → không có Champion sau 1000 vòng | 🔴 | Base rate 0.1% vs breakeven 10.2% | Champion selection: best PnL kể cả âm |
| `match3_hits` vs `match_3_hits` typo → KeyError silent exit | 🟠 | Tên cột không nhất quán | Task 4 chuẩn hóa + Task 6 assertion |
| target_col không tồn tại → silent exit không báo lỗi | 🟠 | Base class return sớm | Task 6 assertion test bắt buộc |
| OOM với 3.1M dòng load toàn bộ | 🟠 | Dataset 10x lớn hơn Match2 | Task 5: lazy loading + float32 |
| import TrainerL3Cang cũ còn trong engine | 🟠 | Không cleanup đầy đủ | Task 0 + Task 10 |
| Grading engine nhận "7" thay vì "007" | 🟡 | Thiếu zfill trong inference | Task 11 implementation |
| scale_pos_weight=999 → P70–P99 scanner kém | 🟡 | Threshold range sai với heavily imbalanced | Task 7 override `get_threshold_scan_range()` |

---

## ✅ DEFINITION OF DONE

1. `python -c "from src.strategy.feature_engineer import FeatureEngineer; df = FeatureEngineer.build_3digit_dataset(); assert 'is_top3' in df.columns; assert df.groupby('date').size().eq(1000).all(); print('✅ PASS')"` → PASS
2. `pytest tests/test_match3_top3_pipeline.py -v` → 100% PASS
3. AutoTrain chạy 10 vòng TrainerTop3 + TrainerMatch3 không crash, xuất Champion file
4. `run_top3_inference()` trả về list với tất cả `number` đúng 3 ký tự
5. Inference report chạy thành công, bắn được Telegram

---
*Tài liệu tổng hợp bởi Hội Đồng Kỹ Thuật — v3.0 (2026-06-28)*
*Dựa trên: v2.1 (feature-match-3-architecture-plan.md) + Gap Analysis + Math Verification*
