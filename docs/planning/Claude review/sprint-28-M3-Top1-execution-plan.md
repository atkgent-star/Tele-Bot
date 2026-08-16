# Sprint 28 — M3_Top ML Evolution: Execution Plan Chi Tiết
*Dành cho AI Agent thực thi — không tự sáng tác ngoài phạm vi task*
*Tác giả: Hội đồng chuyên gia | Ngày: 2026-06-16 | Trạng thái: Ready for execution*

---

## Nguyên tắc thực thi (AI Agent PHẢI đọc trước)

1. **Không tự sáng tác logic nghiệp vụ.** Mọi threshold (ngưỡng số), tên biến, tên cột đều được định nghĩa cụ thể trong task. Nếu không có → dừng và hỏi.
2. **Không overwrite file đang chạy production** mà không có backup. Luôn tạo file mới hoặc branch riêng.
3. **Thứ tự thực thi là cứng.** Không làm Epic 2 trước khi Epic 1 Task 1.2 hoàn tất. Không làm Epic 4 trước khi Epic 3 hoàn tất.
4. **Mỗi task có Definition of Done (DoD).** Chỉ đánh dấu `[x]` khi DoD được thỏa mãn hoàn toàn.
5. **Gặp lỗi không rõ nguyên nhân → dừng, ghi log, báo cáo.** Không tự đoán và tiếp tục.

---

## Tổng quan kiến trúc Sprint 28

```
DATA LAYER (đã có sẵn)
├── feature_engineer.py → cột m3_{engine}_{variant}_lag1  (5 engines)
├── daily_draws (10 năm MB: 2016-2026)
└── Partition: [2016-2020] train | [2021-2023] val | [2024-2026H1] holdout LOCKED

EPIC 1 — XGBoost integration
├── Task 1.1: Audit 5 engine columns (đã 50% done)
└── Task 1.2: Activate M3_Top trong trainer config

EPIC 2 — Evolutionary Gym
├── Task 2.1: Mở rộng search space Optuna
├── Task 2.2: Block Random Split validator
└── Task 2.3: Dry run 5 generations

EPIC 3 — Risk Guard
├── Task 3.1: Tạo m3_top_risk_manager.py
├── Task 3.2: Rolling PnL calculator
└── Task 3.3: Circuit breaker rules

EPIC 4 — Blind Test & QA Report
├── Task 4.1: Full evolution train
├── Task 4.2: Blind backtest trên holdout
└── Task 4.3: QA Report export
```

---

## Pre-flight checklist (PHẢI pass trước khi bắt đầu Epic 1)

```
□ feature_engineer.py tồn tại và có thể import được
□ Cột m3_bz_time_lag1, m3_qm_time_lag1, m3_mh_time_lag1,
  m3_bz_personal_lag1, m3_qm_personal_lag1 TỒN TẠI trong output DataFrame
□ evolutionary_gym.py tồn tại (dù chưa có M3_Top)
□ random_split_validator.py tồn tại
□ Dữ liệu daily_draws có từ 2016-01-01 đến ít nhất 2026-05-31
□ Thư mục models/m3_top/ tồn tại hoặc có quyền tạo mới
□ File config/trainer_config.yaml (hoặc .json) tồn tại
```

Nếu bất kỳ item nào fail → dừng, báo cáo file/path bị thiếu, không tiếp tục.

---

## Epic 1 — XGBoost Integration cho M3_Top

### Task 1.1 — Audit sparse matrix M3_Top (đã 50% done)

**Mục tiêu:** Xác nhận đủ 5 engine columns trong feature matrix.

**Thực thi:**

```python
# Chạy script audit này, KHÔNG sửa gì nếu output đúng
import pandas as pd

def audit_m3_top_columns(df: pd.DataFrame) -> dict:
    REQUIRED_COLUMNS = [
        "m3_bz_time_lag1",       # Bát Tự thời gian
        "m3_qm_time_lag1",       # Kỳ Môn thời gian
        "m3_mh_time_lag1",       # Mai Hoa thời gian
        "m3_bz_personal_lag1",   # Bát Tự cá nhân
        "m3_qm_personal_lag1",   # Kỳ Môn cá nhân
    ]
    results = {}
    for col in REQUIRED_COLUMNS:
        exists = col in df.columns
        null_pct = df[col].isnull().mean() * 100 if exists else None
        results[col] = {
            "exists": exists,
            "null_pct": round(null_pct, 2) if null_pct is not None else "N/A",
            "dtype": str(df[col].dtype) if exists else "N/A",
            "sample_values": df[col].dropna().head(3).tolist() if exists else [],
        }

    missing = [c for c, r in results.items() if not r["exists"]]
    if missing:
        raise AssertionError(f"MISSING COLUMNS: {missing}")

    print("[AUDIT PASS] Tất cả 5 engine columns tồn tại")
    for col, info in results.items():
        print(f"  {col}: null={info['null_pct']}%, dtype={info['dtype']}")
    return results
```

**Definition of Done Task 1.1:**
- [ ] Script chạy không có exception
- [ ] 5 cột đều `exists=True`
- [ ] Null percentage < 50% cho mỗi cột (nếu > 50% → báo cáo, không tiếp tục)
- [ ] Ghi kết quả vào `logs/audit_m3_top_columns_{date}.json`

---

### Task 1.2 — Cập nhật trainer config

**Mục tiêu:** Kích hoạt M3_Top trong pipeline train XGBoost mà không thay đổi các target khác.

**File cần sửa:** `config/trainer_config.yaml` (hoặc tên file config hiện tại của hệ thống)

**Thay đổi cụ thể — chỉ thêm block này, không xóa gì:**

```yaml
# Thêm vào section trainers (giữ nguyên các trainer đã có)
trainers:
  # ... (các trainer hiện có, KHÔNG CHẠM VÀO) ...

  m3_top:
    enabled: true
    target_column: "is_top2_hit"       # Cột label: 1 nếu số Hit giải ĐB, 0 nếu không
    feature_prefix: "m3_"              # Chỉ dùng cột bắt đầu bằng m3_
    feature_columns:
      - "m3_bz_time_lag1"
      - "m3_qm_time_lag1"
      - "m3_mh_time_lag1"
      - "m3_bz_personal_lag1"
      - "m3_qm_personal_lag1"
    model_output_path: "models/m3_top/champion.json"
    scale_pos_weight: "auto"           # Tính tự động từ class distribution
    xgboost_params:
      n_estimators: 300
      max_depth: 4
      learning_rate: 0.05
      subsample: 0.8
      colsample_bytree: 0.8
      eval_metric: "auc"
      early_stopping_rounds: 40
      random_state: 42
```

**Lý do `scale_pos_weight: "auto"`:** Top2 baseline ≈ 1% (1/100). Nếu dùng giá trị cứng sẽ sai khi data thay đổi. Code tính:

```python
def compute_scale_pos_weight(y_train: pd.Series) -> float:
    """Tính scale_pos_weight tự động từ tập train."""
    neg = (y_train == 0).sum()
    pos = (y_train == 1).sum()
    if pos == 0:
        raise ValueError("Không có positive samples trong tập train!")
    spw = neg / pos
    print(f"[CONFIG] scale_pos_weight = {spw:.2f} (neg={neg}, pos={pos})")
    return spw
```

**Definition of Done Task 1.2:**
- [ ] Config file được sửa và parse được bằng yaml.safe_load()
- [ ] Block `m3_top` có đủ 5 trường bắt buộc: enabled, target_column, feature_columns, model_output_path, xgboost_params
- [ ] Thư mục `models/m3_top/` được tạo nếu chưa có
- [ ] Chạy smoke test: `python -c "import yaml; c=yaml.safe_load(open('config/trainer_config.yaml')); assert c['trainers']['m3_top']['enabled']"` không có lỗi
- [ ] Git commit với message: `feat(epic1): activate M3_Top in trainer config`

---

## Epic 2 — Evolutionary Gym & Block Random Time-Split

> **CẢNH BÁO cho AI Agent:** Epic này có rủi ro Data Leakage cao nhất. Đọc kỹ phần "Guard clause" trước khi viết bất kỳ dòng code nào.

### Guard clause bắt buộc trước Epic 2

Trước khi sửa `evolutionary_gym.py` và `random_split_validator.py`, phải implement `DataPartitionGuard`:

```python
# File: src/utils/partition_guard.py
# TẠO FILE MỚI NÀY, không sửa file nào khác trước

import pandas as pd
from pathlib import Path
import json
import logging

HOLDOUT_START_DATE = "2024-01-01"   # CỨNG — không thay đổi
HOLDOUT_END_DATE   = "2026-12-31"   # CỨNG — không thay đổi

class DataPartitionGuard:
    """
    Bảo vệ holdout partition khỏi bị đọc trong quá trình train/tune.
    Raise ValueError ngay lập tức nếu bất kỳ code nào cố load holdout data
    trong ML context.
    """
    _ml_mode: bool = True  # Mặc định: locked

    @classmethod
    def check_date_range(cls, start: str, end: str, caller: str = "unknown"):
        if not cls._ml_mode:
            return  # Đã unlock — cho phép
        start_ts = pd.Timestamp(start)
        end_ts   = pd.Timestamp(end)
        holdout_ts = pd.Timestamp(HOLDOUT_START_DATE)
        if end_ts >= holdout_ts:
            raise ValueError(
                f"[PARTITION VIOLATION] {caller} cố đọc data từ {start} đến {end}.\n"
                f"Holdout bắt đầu từ {HOLDOUT_START_DATE}.\n"
                f"Gọi DataPartitionGuard.unlock_for_final_eval() nếu đây là lần Allocate mù cuối."
            )

    @classmethod
    def unlock_for_final_eval(cls, reason: str, approved_by: str = "human"):
        """
        Chỉ được gọi ở Epic 4 Task 4.2.
        KHÔNG gọi trong Epic 1, 2, 3.
        """
        cls._ml_mode = False
        log_entry = {
            "event": "HOLDOUT_UNLOCKED",
            "reason": reason,
            "approved_by": approved_by,
            "timestamp": pd.Timestamp.now().isoformat(),
        }
        Path("logs/partition_audit.jsonl").parent.mkdir(exist_ok=True)
        with open("logs/partition_audit.jsonl", "a") as f:
            f.write(json.dumps(log_entry) + "\n")
        logging.warning(f"[PARTITION] Holdout unlocked: {reason}")
```

**DoD Guard clause:**
- [ ] File `src/utils/partition_guard.py` tạo xong
- [ ] Test: `from src.utils.partition_guard import DataPartitionGuard; DataPartitionGuard.check_date_range("2023-01-01", "2025-01-01")` phải raise ValueError
- [ ] Test: `DataPartitionGuard.check_date_range("2016-01-01", "2023-12-31")` phải pass không có lỗi

---

### Task 2.1 — Mở rộng search space Evolutionary Gym

**File cần sửa:** `evolutionary_gym.py`

**Thêm vào search space của Optuna — không xóa biến hiện có:**

```python
# Trong hàm objective() của Optuna, thêm các dòng này:

def objective(trial: optuna.Trial) -> float:
    # ── Các hyperparameters đã có (KHÔNG THAY ĐỔI) ──
    # ...existing params...

    # ── Thêm mới cho M3_Top ──
    train_window_size = trial.suggest_int(
        name="m3_top_train_window",
        low=30,
        high=180,
        step=10,          # Bước nhảy 10 ngày, tránh search space quá lớn
    )
    predict_window_size = trial.suggest_int(
        name="m3_top_predict_window",
        low=1,
        high=14,
        step=1,
    )

    # ── Constraint: predict window phải nhỏ hơn train window ──
    if predict_window_size >= train_window_size:
        raise optuna.TrialPruned("predict_window phải < train_window")

    # ── Truyền vào validator ──
    score = run_block_validation(
        train_window=train_window_size,
        predict_window=predict_window_size,
        target="m3_top",
        # ... các params khác ...
    )
    return score
```

**Definition of Done Task 2.1:**
- [ ] `m3_top_train_window` và `m3_top_predict_window` xuất hiện trong Optuna trial params
- [ ] Constraint predict < train được enforce bằng `TrialPruned`
- [ ] Test chạy 1 trial thủ công không crash
- [ ] Git commit: `feat(epic2): extend Optuna search space for M3_Top`

---

### Task 2.2 — Block Random Split Validator

**File cần sửa:** `random_split_validator.py`

**Logic Block Random Split — implement chính xác theo spec:**

```python
# Thêm vào random_split_validator.py

import numpy as np
import pandas as pd
from src.utils.partition_guard import DataPartitionGuard

def create_random_blocks(
    df: pd.DataFrame,
    block_size_days: int = 30,
    train_ratio: float = 0.70,
    n_iterations: int = 10,
    random_seed: int = 42,
    target_col: str = "is_top2_hit",
) -> list[dict]:
    """
    Băm 10 năm dữ liệu thành blocks ngẫu nhiên.
    Mỗi iteration tạo 1 cặp (train_blocks, val_blocks) không chồng lên nhau.

    QUAN TRỌNG: Chỉ dùng data TRƯỚC holdout_start.
    DataPartitionGuard sẽ raise lỗi nếu df chứa holdout data.
    """
    # Guard: kiểm tra df không chứa holdout data
    max_date = df["date"].max()
    DataPartitionGuard.check_date_range(
        start=str(df["date"].min()),
        end=str(max_date),
        caller="create_random_blocks"
    )

    # Tạo blocks
    all_dates = sorted(df["date"].unique())
    blocks = []
    for i in range(0, len(all_dates), block_size_days):
        block_dates = all_dates[i:i + block_size_days]
        if len(block_dates) >= block_size_days // 2:  # Bỏ block quá ngắn
            blocks.append(block_dates)

    rng = np.random.default_rng(seed=random_seed)
    iterations = []

    for i in range(n_iterations):
        shuffled = rng.permutation(len(blocks))
        n_train_blocks = int(len(blocks) * train_ratio)

        train_idx = set(shuffled[:n_train_blocks])
        val_idx   = set(shuffled[n_train_blocks:])

        # Kiểm tra không overlap
        assert len(train_idx & val_idx) == 0, f"Block overlap tại iteration {i}"

        train_dates = set()
        for idx in train_idx:
            train_dates.update(blocks[idx])
        val_dates = set()
        for idx in val_idx:
            val_dates.update(blocks[idx])

        # Kiểm tra không overlap ở date level
        assert len(train_dates & val_dates) == 0, f"Date overlap tại iteration {i}"

        df_train = df[df["date"].isin(train_dates)].copy()
        df_val   = df[df["date"].isin(val_dates)].copy()

        iterations.append({
            "iteration": i,
            "seed": random_seed + i,
            "n_train_days": len(train_dates),
            "n_val_days": len(val_dates),
            "train_pos_rate": df_train[target_col].mean(),
            "val_pos_rate": df_val[target_col].mean(),
            "df_train": df_train,
            "df_val": df_val,
        })

    return iterations


def run_block_validation(
    df: pd.DataFrame,
    train_window: int,
    predict_window: int,
    target: str = "m3_top",
    n_iterations: int = 10,
    block_size_days: int = 30,
) -> float:
    """
    Chạy Block Random Validation, trả về AUC trung bình.
    Đây là hàm Optuna gọi để lấy score.
    """
    from xgboost import XGBClassifier
    from sklearn.metrics import roc_auc_score
    import yaml

    config = yaml.safe_load(open("config/trainer_config.yaml"))
    feature_cols = config["trainers"][target]["feature_columns"]
    target_col   = config["trainers"][target]["target_column"]

    blocks = create_random_blocks(
        df=df,
        block_size_days=block_size_days,
        n_iterations=n_iterations,
    )

    auc_scores = []
    for block in blocks:
        df_train = block["df_train"]
        df_val   = block["df_val"]

        # Chỉ dùng train_window ngày gần nhất của train block
        cutoff = df_train["date"].max() - pd.Timedelta(days=train_window)
        df_train = df_train[df_train["date"] >= cutoff]

        X_train = df_train[feature_cols].fillna(0)
        y_train = df_train[target_col]
        X_val   = df_val[feature_cols].fillna(0)
        y_val   = df_val[target_col]

        if y_val.sum() == 0:
            continue  # Bỏ block không có positive sample

        spw = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
        model = XGBClassifier(
            n_estimators=200,
            max_depth=4,
            learning_rate=0.05,
            scale_pos_weight=spw,
            eval_metric="auc",
            early_stopping_rounds=20,
            random_state=42,
            verbosity=0,
        )
        model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            verbose=False,
        )
        preds = model.predict_proba(X_val)[:, 1]
        auc = roc_auc_score(y_val, preds)
        auc_scores.append(auc)

    if not auc_scores:
        return 0.5  # Fallback nếu tất cả blocks đều không có positive
    return float(np.mean(auc_scores))
```

**Definition of Done Task 2.2:**
- [ ] `create_random_blocks()` tạo ra blocks không overlap (test với assert)
- [ ] `DataPartitionGuard.check_date_range()` được gọi bên trong hàm
- [ ] `run_block_validation()` trả về float trong khoảng [0, 1]
- [ ] Chạy thử với 3 iterations, không crash
- [ ] In ra report: `iteration, n_train_days, n_val_days, auc` cho mỗi iteration
- [ ] Git commit: `feat(epic2): implement Block Random Split validator`

---

### Task 2.3 — Dry Run 5 Generations

**Mục tiêu:** Kiểm tra Optuna chạy đúng hướng với M3_Top, không crash sau 5 trials.

**Thực thi:**

```python
# Chạy script này, không sửa gì trong lúc dry run
import optuna

def dry_run_m3_top(n_trials: int = 5, timeout_seconds: int = 300):
    """
    Chạy thử 5 trials Optuna cho M3_Top.
    Chỉ để kiểm tra pipeline không crash, không lấy kết quả làm final.
    """
    study = optuna.create_study(
        direction="maximize",
        study_name="m3_top_dry_run",
        sampler=optuna.samplers.TPESampler(seed=42),
    )

    study.optimize(
        func=lambda trial: objective_m3_top(trial),
        n_trials=n_trials,
        timeout=timeout_seconds,
        show_progress_bar=True,
    )

    print(f"\n[DRY RUN] Kết quả {n_trials} trials:")
    print(f"  Best AUC:   {study.best_value:.4f}")
    print(f"  Best params: {study.best_params}")
    print(f"  Trials completed: {len(study.trials)}")
    print(f"  Trials pruned:    {sum(1 for t in study.trials if t.state == optuna.trial.TrialState.PRUNED)}")

    # Kiểm tra kết quả hợp lý
    assert study.best_value > 0.4, f"AUC quá thấp ({study.best_value:.4f}), kiểm tra lại pipeline"
    assert study.best_params.get("m3_top_train_window") is not None, "train_window không được optimize"
    assert study.best_params.get("m3_top_predict_window") is not None, "predict_window không được optimize"

    return study

if __name__ == "__main__":
    dry_run_m3_top(n_trials=5)
```

**Definition of Done Task 2.3:**
- [ ] 5 trials hoàn thành hoặc pruned (không crash)
- [ ] `best_value > 0.4` (AUC tốt hơn random 0.5 là mục tiêu, nhưng > 0.4 là tối thiểu để pipeline đúng)
- [ ] `m3_top_train_window` và `m3_top_predict_window` xuất hiện trong `best_params`
- [ ] Ghi output vào `logs/dry_run_m3_top_{date}.json`
- [ ] Git commit: `test(epic2): dry run 5 generations M3_Top`

---

## Epic 3 — Risk Guard (Market Defender)

### Task 3.1 — Tạo m3_top_risk_manager.py

**Tạo file mới:** `src/risk/m3_top_risk_manager.py`

```python
"""
M3_Top Risk Manager
Theo dõi PnL rolling và kích hoạt circuit breaker khi cần.
KHÔNG tự ý thay đổi threshold mà không có approval.
"""
from __future__ import annotations
import pandas as pd
import numpy as np
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import json
import logging

logger = logging.getLogger(__name__)


class RiskMode(Enum):
    NORMAL            = "normal"             # Hoạt động bình thường
    CAPITAL_PRESERVE  = "capital_preserve"   # Volume = 1 điểm
    VETO              = "veto"               # Đóng băng hoàn toàn


@dataclass
class RiskThresholds:
    """
    Ngưỡng cứng — không thay đổi trong quá trình runtime.
    Muốn thay đổi phải sửa file config và restart.
    """
    # Kích hoạt Capital Preservation Mode
    capital_preserve_consecutive_loss_days: int = 7    # Thua liên tiếp N ngày
    capital_preserve_min_volume: float = 1.0           # Volume tối thiểu khi CP mode

    # Kích hoạt Veto Mode
    veto_hit_rate_threshold: float = 0.26              # Hit rate < 26% → veto
    veto_lookback_days: int = 14                       # Đo trên 14 ngày gần nhất

    # Khôi phục về Normal
    recovery_consecutive_win_days: int = 3             # Thắng liên tiếp 3 ngày → recover
    recovery_min_hit_rate: float = 0.30                # Hit rate > 30% để recover


class M3TopRiskManager:
    def __init__(self,
                 thresholds: RiskThresholds = None,
                 state_file: str = "data/risk_state/m3_top_risk_state.json"):
        self.thresholds = thresholds or RiskThresholds()
        self.state_file = Path(state_file)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self._state = self._load_state()

    # ── State persistence ──────────────────────────────────────────

    def _load_state(self) -> dict:
        if self.state_file.exists():
            with open(self.state_file) as f:
                return json.load(f)
        return {
            "current_mode": RiskMode.NORMAL.value,
            "consecutive_loss_days": 0,
            "consecutive_win_days": 0,
            "last_updated": None,
        }

    def _save_state(self):
        with open(self.state_file, "w") as f:
            json.dump(self._state, f, indent=2, ensure_ascii=False)

    # ── Core calculation ────────────────────────────────────────────

    def compute_rolling_pnl(self,
                             daily_pnl: pd.Series,
                             window: int = 14) -> pd.Series:
        """
        Tính PnL rolling window ngày.
        daily_pnl: Series với index là date, value là PnL ngày đó (VND).
        """
        return daily_pnl.rolling(window=window, min_periods=1).sum()

    def compute_hit_rate(self,
                          daily_hits: pd.Series,
                          window: int = 14) -> float:
        """
        Tính tỷ lệ ngày có hit trong window ngày gần nhất.
        daily_hits: Series với value 1 (có hit) hoặc 0 (không hit).
        """
        recent = daily_hits.tail(window)
        if len(recent) == 0:
            return 0.0
        return float(recent.mean())

    def update(self,
               today_pnl: float,
               today_hit: bool,
               today_date: str) -> RiskMode:
        """
        Cập nhật state sau mỗi ngày và trả về RiskMode hiện tại.

        today_pnl: PnL ngày hôm nay (VND, âm là lỗ)
        today_hit: True nếu M3_Top có ít nhất 1 số Hit hôm nay
        today_date: Ngày hôm nay (YYYY-MM-DD)
        """
        t = self.thresholds

        # Cập nhật consecutive counters
        if today_pnl < 0:
            self._state["consecutive_loss_days"] += 1
            self._state["consecutive_win_days"] = 0
        else:
            self._state["consecutive_loss_days"] = 0
            self._state["consecutive_win_days"] += 1

        self._state["last_updated"] = today_date

        # Transition logic
        current = RiskMode(self._state["current_mode"])

        if current == RiskMode.NORMAL:
            if self._state["consecutive_loss_days"] >= t.capital_preserve_consecutive_loss_days:
                new_mode = RiskMode.CAPITAL_PRESERVE
                logger.warning(f"[RISK] → CAPITAL_PRESERVE: {self._state['consecutive_loss_days']} ngày thua liên tiếp")
            else:
                new_mode = RiskMode.NORMAL

        elif current == RiskMode.CAPITAL_PRESERVE:
            # Check nếu nên upgrade lên VETO
            # (Sẽ được implement ở Task 3.3 với hit_rate calculation đầy đủ)
            if self._state["consecutive_win_days"] >= t.recovery_consecutive_win_days:
                new_mode = RiskMode.NORMAL
                logger.info(f"[RISK] → NORMAL: {self._state['consecutive_win_days']} ngày thắng liên tiếp")
            else:
                new_mode = RiskMode.CAPITAL_PRESERVE

        elif current == RiskMode.VETO:
            if self._state["consecutive_win_days"] >= t.recovery_consecutive_win_days:
                new_mode = RiskMode.CAPITAL_PRESERVE  # Recover từ từ, không nhảy thẳng về NORMAL
                logger.info("[RISK] VETO → CAPITAL_PRESERVE: bắt đầu phục hồi")
            else:
                new_mode = RiskMode.VETO

        else:
            new_mode = current

        self._state["current_mode"] = new_mode.value
        self._save_state()
        return new_mode

    def get_current_mode(self) -> RiskMode:
        return RiskMode(self._state["current_mode"])

    def get_volume_multiplier(self) -> float:
        """Trả về hệ số nhân volume dựa trên mode hiện tại."""
        mode = self.get_current_mode()
        multipliers = {
            RiskMode.NORMAL: 1.0,
            RiskMode.CAPITAL_PRESERVE: self.thresholds.capital_preserve_min_volume,
            RiskMode.VETO: 0.0,  # Đóng băng hoàn toàn
        }
        return multipliers[mode]
```

**Definition of Done Task 3.1:**
- [ ] File `src/risk/m3_top_risk_manager.py` tạo xong
- [ ] `RiskMode` enum có đúng 3 giá trị: NORMAL, CAPITAL_PRESERVE, VETO
- [ ] `RiskThresholds` có đủ 6 thresholds
- [ ] State được save/load từ JSON file
- [ ] Test cơ bản: khởi tạo manager, gọi `update()` 10 lần với PnL âm → check mode chuyển sang CAPITAL_PRESERVE
- [ ] Git commit: `feat(epic3): create M3TopRiskManager`

---

### Task 3.2 — Rolling PnL Calculator

**Thêm vào `m3_top_risk_manager.py`:**

```python
def compute_daily_pnl_from_grading(
        grading_df: pd.DataFrame,
        bet_amount_per_number: float = 23_000,   # VND, Combo offline
        payout_per_hit: float = 80_000,          # VND, ăn Combo offline
) -> pd.Series:
    """
    Tính PnL thực tế từng ngày dựa trên kết quả grading.

    grading_df cần có columns:
        - date: ngày
        - numbers_bet: list các số M3_Top Top xuất hôm đó
        - numbers_hit: list các số thực sự Hit
    """
    if not all(c in grading_df.columns for c in ["date", "numbers_bet", "numbers_hit"]):
        raise ValueError("grading_df thiếu cột bắt buộc: date, numbers_bet, numbers_hit")

    daily_pnl = {}
    for _, row in grading_df.iterrows():
        n_bet  = len(row["numbers_bet"])
        n_hit  = len(set(row["numbers_bet"]) & set(row["numbers_hit"]))
        cost   = n_bet * bet_amount_per_number
        revenue = n_hit * payout_per_hit
        daily_pnl[row["date"]] = revenue - cost

    return pd.Series(daily_pnl).sort_index()
```

**Definition of Done Task 3.2:**
- [ ] Hàm nhận đúng input format (grading_df với 3 cột)
- [ ] PnL tính đúng: `PnL = (n_hit × 80_000) - (n_bet × 23_000)`
- [ ] Test với dữ liệu mock: 5 số đặt, 2 số Hit → PnL = 2×80k - 5×23k = 160k - 115k = 45k
- [ ] Git commit: `feat(epic3): add rolling PnL calculator`

---

### Task 3.3 — Circuit Breaker Rules

**Thêm method `check_and_apply_veto()` vào `M3TopRiskManager`:**

```python
def check_and_apply_veto(self, daily_hits: pd.Series) -> RiskMode:
    """
    Kiểm tra hit rate và kích hoạt VETO nếu cần.
    Gọi sau update() mỗi ngày.

    daily_hits: Series {date: 0/1} trong N ngày gần nhất
    """
    t = self.thresholds
    hit_rate = self.compute_hit_rate(daily_hits, window=t.veto_lookback_days)
    current = self.get_current_mode()

    # Rule: Hit rate < 26% trong 14 ngày → VETO
    if hit_rate < t.veto_hit_rate_threshold:
        if current != RiskMode.VETO:
            self._state["current_mode"] = RiskMode.VETO.value
            self._save_state()
            logger.warning(
                f"[RISK] → VETO: hit_rate={hit_rate:.1%} < "
                f"threshold={t.veto_hit_rate_threshold:.1%} "
                f"(measured over {t.veto_lookback_days} days)"
            )
    return self.get_current_mode()
```

**Tích hợp vào nightly maintenance — thêm block này:**

```python
# Trong nightly_maintenance.py, sau khi grading xong:
from src.risk.m3_top_risk_manager import M3TopRiskManager, RiskMode

risk_manager = M3TopRiskManager()

# Cập nhật state
mode = risk_manager.update(
    today_pnl=today_m3_top_pnl,      # Lấy từ grading result
    today_hit=today_m3_top_had_hit,   # True/False
    today_date=today_str,
)

# Check veto
mode = risk_manager.check_and_apply_veto(last_14_days_hits)

# Áp dụng volume multiplier
volume_multiplier = risk_manager.get_volume_multiplier()
logger.info(f"[RISK] M3_Top mode={mode.value}, volume_multiplier={volume_multiplier}")

# Nếu VETO: skip M3_Top signal hoàn toàn
if mode == RiskMode.VETO:
    logger.warning("[RISK] M3_Top VETO active — skipping signal generation")
    m3_top_signals = []
elif mode == RiskMode.CAPITAL_PRESERVE:
    # Volume về mức tối thiểu (1 điểm)
    m3_top_signals = m3_top_signals[:1]  # Chỉ giữ số có confidence cao nhất
```

**Definition of Done Task 3.3:**
- [ ] `check_and_apply_veto()` chuyển mode sang VETO khi hit_rate < 0.26 trên 14 ngày
- [ ] `get_volume_multiplier()` trả về 0.0 khi VETO, 1.0 khi NORMAL, min_volume khi CAPITAL_PRESERVE
- [ ] Integration code trong nightly_maintenance.py không crash
- [ ] Test scenario: 14 ngày toàn thua → VETO → 3 ngày thắng → CAPITAL_PRESERVE
- [ ] Git commit: `feat(epic3): add circuit breaker rules`

---

## Epic 4 — Blind Test & QA Report

> **YÊU CẦU:** Epic 4 chỉ được bắt đầu khi Epic 1, 2, 3 đều có status `[x]` trên tất cả DoD.

### Task 4.1 — Full Evolution Train

**Thực thi:**

```python
# Chạy full Optuna study với n_trials đủ lớn
import optuna

FULL_EVOLUTION_CONFIG = {
    "n_trials": 100,              # Đủ để Optuna hội tụ
    "n_jobs": 1,                  # Chạy tuần tự trên SER8, tránh race condition
    "timeout_seconds": 3600 * 4,  # Max 4 giờ
    "study_name": "m3_top_sprint28_v1",
    "storage": "sqlite:///data/optuna/m3_top_sprint28.db",  # Persist để resume nếu crash
}

study = optuna.create_study(
    direction="maximize",
    study_name=FULL_EVOLUTION_CONFIG["study_name"],
    storage=FULL_EVOLUTION_CONFIG["storage"],
    load_if_exists=True,  # Resume nếu đã chạy trước
    sampler=optuna.samplers.TPESampler(seed=42),
    pruner=optuna.pruners.MedianPruner(n_startup_trials=10),
)

study.optimize(
    func=lambda trial: objective_m3_top(trial),
    n_trials=FULL_EVOLUTION_CONFIG["n_trials"],
    timeout=FULL_EVOLUTION_CONFIG["timeout_seconds"],
    n_jobs=FULL_EVOLUTION_CONFIG["n_jobs"],
    show_progress_bar=True,
)

# Lưu champion model
champion_params = study.best_params
champion_score  = study.best_value
print(f"[CHAMPION] AUC={champion_score:.4f}, params={champion_params}")
```

**Definition of Done Task 4.1:**
- [ ] Study hoàn thành với ít nhất 50 trials (không bị timeout sớm)
- [ ] Champion model được save vào `models/m3_top/champion.json`
- [ ] Champion params được log vào `logs/sprint28_champion_params.json`
- [ ] Git commit: `feat(epic4): save M3_Top champion model`

---

### Task 4.2 — Blind Backtest trên Holdout

> **LƯU Ý QUAN TRỌNG:** Đây là lần DUY NHẤT được phép unlock holdout. Sau khi unlock và chạy, kết quả là final — không được tune lại.

```python
from src.utils.partition_guard import DataPartitionGuard

# ── Unlock holdout MỘT LẦN DUY NHẤT ──
DataPartitionGuard.unlock_for_final_eval(
    reason="Sprint 28 Epic 4 blind backtest — champion model đã finalized",
    approved_by="human_reviewer",
)

# ── Load holdout data (2024-2026H1) ──
df_holdout = load_data(
    start=DataPartitionGuard.HOLDOUT_START_DATE,
    end="2026-06-16",
)

# ── Chạy inference với champion model (không retrain) ──
from xgboost import XGBClassifier
import json

with open("models/m3_top/champion.json") as f:
    champion_params = json.load(f)

# Load model đã train trên train+val data
model = XGBClassifier()
model.load_model("models/m3_top/champion.json")

feature_cols = champion_params["feature_columns"]
X_holdout = df_holdout[feature_cols].fillna(0)
y_holdout = df_holdout["is_top2_hit"]

preds = model.predict_proba(X_holdout)[:, 1]
```

**Definition of Done Task 4.2:**
- [ ] `DataPartitionGuard.unlock_for_final_eval()` được gọi với reason rõ ràng
- [ ] Audit log xuất hiện trong `logs/partition_audit.jsonl`
- [ ] Inference chạy không crash
- [ ] Predictions được lưu vào `data/results/sprint28_holdout_predictions.parquet`

---

### Task 4.3 — QA Report Export

**Schema bắt buộc của QA Report:**

```python
from dataclasses import dataclass, asdict
import json

@dataclass
class Sprint28QAReport:
    # Metadata
    sprint_id: str = "sprint_28"
    report_date: str = ""
    model_version: str = "m3_top_v1"
    champion_params: dict = None

    # Holdout period
    holdout_start: str = "2024-01-01"
    holdout_end: str = "2026-06-16"
    holdout_total_days: int = 0

    # Performance metrics
    auc_holdout: float = 0.0
    hit_rate_top2: float = 0.0          # Tỷ lệ ngày M3_Top đoán Hit Top2
    hit_rate_baseline: float = 0.01     # Baseline = 1/100

    # PnL metrics
    total_pnl_vnd: float = 0.0
    avg_daily_pnl_vnd: float = 0.0
    max_drawdown_pct: float = 0.0       # % drawdown tối đa
    max_consecutive_loss_days: int = 0
    sharpe_ratio: float = 0.0

    # Risk Guard activation
    capital_preserve_days: int = 0      # Số ngày ở Capital Preserve mode
    veto_days: int = 0                  # Số ngày bị VETO
    normal_days: int = 0                # Số ngày ở Normal mode

    # Verdict
    passed_min_criteria: bool = False   # PnL > 0 và AUC > 0.52
    deployment_recommendation: str = "" # "DEPLOY" | "HOLD" | "REJECT"
    notes: str = ""

    def save(self, path: str = "reports/sprint28_qa_report.json"):
        import pathlib
        pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        print(f"[QA REPORT] Saved to {path}")

    def print_summary(self):
        print(f"""
╔══════════════════════════════════════════════╗
║  Sprint 28 — M3_Top QA Report                ║
╠══════════════════════════════════════════════╣
║  Holdout period: {self.holdout_start} → {self.holdout_end}
║  Total days:     {self.holdout_total_days}
╠══════════════════════════════════════════════╣
║  AUC (holdout):  {self.auc_holdout:.4f}
║  Hit rate Top2:  {self.hit_rate_top2:.2%}  (baseline: {self.hit_rate_baseline:.2%})
║  Total PnL:      {self.total_pnl_vnd:,.0f} VND
║  Max Drawdown:   {self.max_drawdown_pct:.1%}
║  Max loss streak: {self.max_consecutive_loss_days} ngày
║  Sharpe Ratio:   {self.sharpe_ratio:.2f}
╠══════════════════════════════════════════════╣
║  Risk Guard:
║    Normal days:  {self.normal_days}
║    CP mode days: {self.capital_preserve_days}
║    Veto days:    {self.veto_days}
╠══════════════════════════════════════════════╣
║  Verdict: {"PASS" if self.passed_min_criteria else "FAIL"}
║  Recommendation: {self.deployment_recommendation}
╚══════════════════════════════════════════════╝
        """)
```

**Tiêu chí pass/fail tối thiểu:**

```python
def evaluate_qa_report(report: Sprint28QAReport) -> Sprint28QAReport:
    """Điền verdict dựa trên kết quả."""
    min_auc   = 0.52   # Tốt hơn random (0.50) có ý nghĩa
    min_pnl   = 0      # Ít nhất hòa vốn trên holdout
    max_dd    = 0.60   # Max drawdown không quá 60% vốn

    criteria_pass = (
        report.auc_holdout >= min_auc and
        report.total_pnl_vnd >= min_pnl and
        report.max_drawdown_pct <= max_dd
    )

    report.passed_min_criteria = criteria_pass
    if criteria_pass:
        report.deployment_recommendation = "DEPLOY"
    elif report.auc_holdout >= min_auc and report.total_pnl_vnd < 0:
        report.deployment_recommendation = "HOLD — AUC ok nhưng PnL âm, cần tune Risk Guard"
    else:
        report.deployment_recommendation = "REJECT — không đủ tiêu chí tối thiểu"

    return report
```

**Definition of Done Task 4.3:**
- [ ] `Sprint28QAReport` có đủ tất cả fields trong schema
- [ ] `passed_min_criteria` được tính đúng theo 3 tiêu chí (AUC, PnL, Max DD)
- [ ] Report được save vào `reports/sprint28_qa_report.json`
- [ ] `print_summary()` in ra bảng dễ đọc
- [ ] Git commit: `feat(epic4): generate QA report Sprint 28`
- [ ] Git tag: `sprint28-complete`

---

## Tổng kết thứ tự thực thi

```
Pre-flight checklist
    ↓
[Epic 1] Task 1.1 → Task 1.2
    ↓
[Guard] Tạo DataPartitionGuard (bắt buộc trước Epic 2)
    ↓
[Epic 2] Task 2.1 → Task 2.2 → Task 2.3
    ↓
[Epic 3] Task 3.1 → Task 3.2 → Task 3.3
    ↓
[Epic 4] Task 4.1 → Task 4.2 → Task 4.3
    ↓
Git tag: sprint28-complete
```

**Không được đảo thứ tự. Không được bỏ qua DoD.**

---

## Xử lý lỗi — AI Agent làm theo đúng bảng này

| Tình huống | Hành động |
|---|---|
| Pre-flight có item fail | Dừng, báo file/path bị thiếu, không tiếp tục |
| Audit Task 1.1 có cột missing | Dừng, báo cột nào thiếu, không tự thêm |
| Null % > 50% ở Task 1.1 | Dừng, báo, không tiếp tục |
| Optuna crash ở Epic 2 | Vào `/debug` mode, không tự đoán lỗi |
| Block validation AUC < 0.4 sau 5 trials | Báo cáo, kiểm tra lại feature_columns |
| DataPartitionGuard raise lỗi | Dừng ngay, KHÔNG bypass |
| QA Report REJECT | Báo cáo, KHÔNG tự deploy |
| Bất kỳ exception không rõ nguyên nhân | Dừng, ghi stacktrace vào logs/, báo cáo |

---

*Execution plan được tạo bởi Hội đồng chuyên gia AI*
*Sprint 28 | M3_Top ML Evolution | 2026-06-16*
*Liên kết: sprint-20-master-plan-review.md · matrix-pattern-mining-review.md*
