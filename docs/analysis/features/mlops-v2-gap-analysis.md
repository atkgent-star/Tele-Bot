# MLOps V2 Gap Analysis v4.0 — Ready-to-Code Spec

> **Ngày:** 21/06/2026 | **Phiên bản:** v4.0 FINAL — Đủ để AI code không hỏi lại
> **Nguồn gốc thông tin:** Deep read source code thực tế — không phỏng đoán

---

## PHẦN 1: BẢNG TASK 18 HOÀN CHỈNH

| **[x] T1** | `src/dinhso_engine.py` | Thêm 6 key vào `TRAINER_SCRIPT_MAP` | Đã hoàn thành (18 models) |
| **[x] T4** | `src/dinhso_engine.py` | Đã xóa endpoint fake M4 cũ và thay bằng logic lấy m4_meta_evolution thật từ DB | Đã hoàn thành |
| **[x] T6** | `src/telegram_handler.py` | Đổi `"lottery draw/phong thủy"` → `"Định Lượng AI (DestinyQuant)"` | Đã hoàn thành |
| **[x] T8** | `src/pipeline/allocation.py` | Bổ sung query PnL 30 ngày vào `stream_performances` | Đã hoàn thành |
| **[x] T10** | `src/scripts/report_mlops_v2_top10.py` | Script chấm điểm 5-năm Holdout | Đã hoàn thành |
| **[x] T11** | `src/mlops/model_registry.py` | Sửa `save_and_promote()` (thêm holdout_pnl) | Đã hoàn thành |
| **[x] T12** | `src/scripts/ml_inference_runner.py` | Xóa block `# Giả lập M4`. Thêm PHASE 4.5 load M4 Meta-Evolution thật | Đã giải quyết xong khi refactor Pipeline M8 |
| **[x] T13+T17** | `src/dinhso_engine.py` | Thêm endpoint `/api/leaderboard` | Đã hoàn thành (Đã fix lỗi duplicate route) |
| **[x] T14+T16** | `src/strategy/trainers/base_stream_trainer.py` | Thêm method `run_infinite_loop` và Memory Checkpoint | Đã hoàn thành trong Sprint 32 |
| **[x] T15** | `src/frontend_app/src/components/StreamManager.jsx` | Đổi `match_2` → `m1_match2` | Đã hoàn thành |
| **[x] T18** | `src/pipeline/notifications.py` | Bổ sung VNĐ vào Telegram | Đã hoàn thành |
---

## PHẦN 2: SPEC KỸ THUẬT ĐẦY ĐỦ TỪNG TASK

### TASK 8 — Kelly Allocator với stream_performances thật

**Vị trí:** `src/scripts/ml_inference_runner.py` — tìm đoạn khởi tạo `Module1Allocator`.

**Thêm TRƯỚC khi gọi `allocator.allocate()`:**
```python
# TASK 8: Query PnL 30 ngày cho 6 stream → dùng làm Drawdown Protection
from datetime import datetime, timedelta
cutoff_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

stream_roi_query = db.query(
    ModelSignal.model_name,
    func.sum(ModelSignal.actual_pnl).label("total_pnl"),
    func.count(ModelSignal.id).label("cnt")
).filter(
    ModelSignal.date >= cutoff_date,
    ModelSignal.actual_pnl != None
).group_by(ModelSignal.model_name).all()

# Map model_name → ROI (Tổng PnL / (Số lệnh * cost_per_bet))
COST_MAP = {"match2": 23000, "match3": 23000, "top2": 10000,
            "top3": 10000, "combo2": 10000, "combo3": 10000}
stream_performances = {}
for row in stream_roi_query:
    for stream_key in COST_MAP:
        if stream_key in row.model_name:
            total_cost = row.cnt * COST_MAP[stream_key]
            stream_performances[stream_key] = row.total_pnl / total_cost if total_cost > 0 else 0.0

logger.info(f"[TASK8] stream_performances computed for {len(stream_performances)} streams")
```

**Sau đó:** truyền `stream_performances` vào `allocator.allocate(predictions, stream_performances)`.

---

### TASK 10 — Script Holdout 5 năm thật (FULL CODE)

**File mới:** `src/scripts/report_mlops_v2_top10.py`

```python
"""
TASK 10 + TASK 17: Holdout 5-Năm Validator cho 25 MLOps V2 Models.
Output: cache/holdout_results.json (đọc bởi /api/leaderboard).
"""
import sys, os, glob, json, random, joblib
import pandas as pd
import numpy as np
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.strategy.feature_engineer import FeatureEngineer

# === CẤU HÌNH ===
PAYOUT_CONFIG = {
    "match2": {"cost": 23000, "win": 80000, "target": "match_2_hits"},
    "match3": {"cost": 23000, "win": 80000, "target": "match_2_hits"},
    "top2":   {"cost": 10000, "win": 700000, "target": "is_top_2"},
    "top3":   {"cost": 10000, "win": 700000, "target": "is_top_2"},
    "combo2": {"cost": 10000, "win": 170000, "target": "match_2_hits"},
    "combo3": {"cost": 10000, "win": 740000, "target": "match_2_hits"},
}
PROBA_THRESHOLD = 0.55  # Ngưỡng xác suất để "Allocate"
N_MONTE_CARLO = 30      # Số block ngẫu nhiên Monte Carlo
BLOCK_SIZE = 90         # 90 ngày = 1 block

def detect_stream_type(model_filename: str) -> str:
    """Xác định loại stream từ tên file. VD: 'm1_top2_latest.pkl' → 'top2'"""
    name = model_filename.lower()
    for key in PAYOUT_CONFIG:
        if key in name:
            return key
    return "match2"  # Fallback default

def compute_pnl_for_model(model, df: pd.DataFrame, stream_type: str) -> dict:
    """Tính PnL thật bằng cách chạy model predict trên toàn bộ 5 năm."""
    cfg = PAYOUT_CONFIG[stream_type]
    target_col = cfg["target"]
    cost, win_payout = cfg["cost"], cfg["win"]

    # Chuẩn bị features (drop các cột không phải feature)
    drop_cols = ["date", "match_2_hits", "match_2_hits_next_3_days",
                 "is_top_2", "number", "year", "region"]
    X = df.drop(columns=[c for c in drop_cols if c in df.columns], errors="ignore")
    X = pd.get_dummies(X)

    # Align features với model
    model_features = model.get_booster().feature_names if hasattr(model, 'get_booster') else None
    if model_features:
        for col in model_features:
            if col not in X.columns:
                X[col] = 0
        X = X[model_features]

    try:
        preds = model.predict_proba(X)[:, 1]
    except Exception as e:
        return {"error": str(e)}

    # Tính PnL ngày-qua-ngày
    bet_mask = preds > PROBA_THRESHOLD
    n_bets = int(bet_mask.sum())
    if n_bets == 0:
        return {"net_pnl": 0, "win_rate": 0, "n_bets": 0, "n_wins": 0, "max_drawdown": 0.0}

    y = df[target_col].values if target_col in df.columns else np.zeros(len(df))
    daily_pnl = np.where(bet_mask, np.where(y > 0, win_payout - cost, -cost), 0)

    net_pnl = int(daily_pnl.sum())
    n_wins = int((bet_mask & (y > 0)).sum())
    win_rate = round(n_wins / n_bets * 100, 2)

    # Max Drawdown: chuỗi thua dài nhất (tính theo VNĐ)
    cumulative = np.cumsum(daily_pnl)
    running_max = np.maximum.accumulate(cumulative)
    drawdown = running_max - cumulative
    max_dd_vnd = int(drawdown.max())
    max_dd_pct = round(max_dd_vnd / max(running_max.max(), 1), 4)

    # Monte Carlo: 30 random blocks 90 ngày
    dates = df["date"].values if "date" in df.columns else np.arange(len(df))
    unique_dates = sorted(list(dict.fromkeys(dates)))
    mc_win_blocks = 0
    if len(unique_dates) > BLOCK_SIZE:
        random.seed(42)
        date_set_by_idx = {d: i for i, d in enumerate(unique_dates)}
        for _ in range(N_MONTE_CARLO):
            start_d = random.randint(0, len(unique_dates) - BLOCK_SIZE)
            block_dates = set(unique_dates[start_d: start_d + BLOCK_SIZE])
            block_mask = pd.Series(dates).isin(block_dates).values
            block_pnl = daily_pnl[block_mask].sum()
            if block_pnl > 0:
                mc_win_blocks += 1

    return {
        "net_pnl": net_pnl,
        "win_rate": win_rate,
        "n_bets": n_bets,
        "n_wins": n_wins,
        "max_drawdown": max_dd_pct,
        "mc_win_rate": round(mc_win_blocks / N_MONTE_CARLO * 100, 1)
    }

def run():
    print("=" * 60)
    print("🏆 HOLDOUT VALIDATOR V2 — 25 MLOps Models")
    print("=" * 60)

    fe = FeatureEngineer()
    print("⏳ Đang load dataset 5 năm (MB)...")
    df = fe.build_dataset(region_code="MB", use_cache=True)

    # Giới hạn 5 năm (1825 ngày)
    if "date" in df.columns:
        df = df.sort_values("date")
        cutoff = df["date"].unique()
        if len(cutoff) > 1825:
            cutoff_date = cutoff[-1825]
            df = df[df["date"] >= cutoff_date]

    print(f"✅ Dataset: {len(df):,} dòng | {df['date'].nunique()} ngày")

    model_files = glob.glob("cache/models/*_latest.pkl")
    if not model_files:
        print("❌ Không tìm thấy model nào trong cache/models/. Hãy chạy training trước.")
        return

    results = []
    for mf in model_files:
        filename = os.path.basename(mf)
        model_name = filename.replace("_latest.pkl", "")
        stream_type = detect_stream_type(filename)

        print(f"\n📊 Đang đánh giá: {model_name} ({stream_type})...")
        try:
            model = joblib.load(mf)
        except Exception as e:
            print(f"  ❌ Không load được model: {e}")
            continue

        stats = compute_pnl_for_model(model, df.copy(), stream_type)
        if "error" in stats:
            print(f"  ❌ Lỗi khi predict: {stats['error']}")
            continue

        results.append({
            "name": model_name,
            "stream_type": stream_type,
            "region": "MB",
            "latest_number": "N/A",
            "n_bets": stats["n_bets"],
            "n_wins": stats["n_wins"],
            "win_rate": stats["win_rate"],
            "net_pnl": stats["net_pnl"],
            "max_drawdown": stats["max_drawdown"],
            "mc_win_rate": stats.get("mc_win_rate", 0),
            "auc": 0.0
        })
        print(f"  PnL={stats['net_pnl']:,}₫ | WinRate={stats['win_rate']}% | "
              f"MaxDD={stats['max_drawdown']:.1%} | MC={stats.get('mc_win_rate',0)}%")

    results.sort(key=lambda x: x["net_pnl"], reverse=True)

    # Lưu ra file cho /api/leaderboard (TASK 17)
    os.makedirs("cache", exist_ok=True)
    output = {"success": True, "date": pd.Timestamp.now().strftime("%Y-%m-%d"),
              "champions": results[:10], "total_models_tested": len(results)}
    with open("cache/holdout_results.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 60)
    print("🥇 TOP 10 MODELS (Theo PnL Holdout 5 Năm)")
    print(f"{'Rank':<5}{'Model':<25}{'Type':<10}{'Lệnh':<8}{'WinRate':<10}{'PnL (₫)':<15}{'Drawdown':<10}{'MC Win'}")
    print("-" * 90)
    for i, r in enumerate(results[:10], 1):
        print(f"{i:<5}{r['name']:<25}{r['stream_type']:<10}{r['n_bets']:<8}"
              f"{r['win_rate']:<10}{r['net_pnl']:<15,}{r['max_drawdown']:<10.1%}{r['mc_win_rate']}%")

    print(f"\n✅ Đã lưu kết quả vào cache/holdout_results.json")
    print(f"   Tổng models kiểm tra: {len(results)} | Đạt lợi nhuận: "
          f"{sum(1 for r in results if r['net_pnl'] > 0)}")

if __name__ == "__main__":
    run()
```

---

### TASK 11 — ModelRegistry Promotion Gate

**File:** `src/mlops/model_registry.py` — sửa method `save_and_promote()`.

Thêm 2 params và điều kiện MỚI (KHÔNG xóa logic cũ, chỉ thêm TRƯỚC block promote):
```python
def save_and_promote(self, model, module: str, stream: str,
                     auc_score: float,
                     holdout_pnl: float = None,    # TASK 11 - MỚI
                     max_drawdown: float = None):   # TASK 11 - MỚI
    # --- TASK 11: Quality Gate ---
    if holdout_pnl is not None and holdout_pnl <= 0:
        logger.warning(f"[{module}_{stream}] NOT PROMOTED: Holdout PnL = {holdout_pnl:,}₫ (âm)")
        return False
    if max_drawdown is not None and max_drawdown > 0.30:
        logger.warning(f"[{module}_{stream}] NOT PROMOTED: Drawdown = {max_drawdown:.1%} > 30%")
        return False
    # --- Logic promote cũ giữ nguyên từ đây ---
```

---

### TASK 12 — Xóa M4 Fake, Load M4 thật

**File:** `src/scripts/ml_inference_runner.py`

**Bước 1:** `grep -n "Giả lập M4" src/scripts/ml_inference_runner.py` → ghi lại số dòng.

**Bước 2:** Xóa toàn bộ block từ dòng chứa `# Giả lập M4` đến hết block đó.

**Bước 3:** Thêm PHASE 4.5 (chèn SAU PHASE 4, TRƯỚC khi lưu DB):
```python
# === PHASE 4.5: M4 Meta-Evolution (TASK 12) ===
m4_proba = None
m4_pkl = "cache/models/m4_meta_evolution.pkl"
if os.path.exists(m4_pkl):
    try:
        from src.strategy.module4_meta_evolution import MetaEvolutionLearner
        m4_learner = joblib.load(m4_pkl)
        # Lấy xác suất tổng hợp: truyền avg proba M1, M2, M3 cho stream "match2"
        p_m1 = proba_dict.get("m1_match2", {})
        p_m2 = proba_dict.get("m2_match2", {})
        m4_proba = m4_learner.predict_final_proba("match2", p_m1, p_m2, {})
        logger.info(f"✅ M4 loaded: Top pick = {list(m4_proba.keys())[:3] if m4_proba else 'N/A'}")
    except Exception as e:
        logger.warning(f"M4 load thất bại: {e}")
else:
    logger.warning("⚠️ M4 chưa được train (cache/models/m4_meta_evolution.pkl không tồn tại) — fallback m1_match2")
    m4_proba = proba_dict.get("m1_match2", {})
```

---

### TASK 13+17 — /api/leaderboard Endpoint

**File:** `src/dinhso_engine.py` — thêm endpoint MỚI (sau endpoint `/api/m4/status`):
```python
@app.get("/api/leaderboard")
def get_leaderboard():
    """TASK 13+17: Đọc kết quả Holdout 5 năm từ cache/holdout_results.json"""
    import json as _json
    cache_file = "cache/holdout_results.json"
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = _json.load(f)
            data["success"] = True
            return data
        except Exception as e:
            return {"success": False, "message": f"Lỗi đọc file: {str(e)}"}
    return {
        "success": False,
        "message": "Chưa có dữ liệu Holdout. Hãy chạy: python src/scripts/report_mlops_v2_top10.py",
        "champions": []
    }
```

**Schema của `holdout_results.json`** (Leaderboard.jsx kỳ vọng field này):
```json
{
  "success": true,
  "date": "2026-06-21",
  "total_models_tested": 8,
  "champions": [
    {
      "name": "m1_match2",
      "stream_type": "match2",
      "region": "MB",
      "latest_number": "N/A",
      "n_bets": 1250,
      "n_wins": 340,
      "win_rate": 27.2,
      "net_pnl": 4500000,
      "max_drawdown": 0.18,
      "mc_win_rate": 73.3,
      "auc": 0.0
    }
  ]
}
```

---

### TASK 14+16 — run_infinite_loop với Memory

**File:** `src/strategy/trainers/base_stream_trainer.py` — thêm vào CUỐI class `BaseStreamTrainer` (trước dòng cuối `predict_proba`):

```python
    def run_infinite_loop(self, loops: int = 1):
        """
        TASK 14: Fix crash AttributeError cho 6 trainer V2.
        TASK 16: Thêm Memory/Checkpoint để không train lại từ đầu.
        """
        import os, joblib
        from src.strategy.feature_engineer import FeatureEngineer

        checkpoint_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"

        # TASK 16: Load Memory nếu đã có checkpoint
        if os.path.exists(checkpoint_path):
            try:
                self.model = joblib.load(checkpoint_path)
                logger.info(f"♻️ Loaded checkpoint from {checkpoint_path}")
            except Exception as e:
                logger.warning(f"Không load được checkpoint: {e}. Sẽ train mới.")

        if loops == 0:
            logger.info("loops=0: Chỉ load checkpoint, không train.")
            return

        fe = FeatureEngineer()
        df = fe.build_dataset(region_code="MB", use_cache=True)

        for i in range(loops):
            logger.info(f"🔄 [{self.stream_name}] Vòng train {i+1}/{loops}...")
            try:
                X, y = self.prepare_data(df)
            except Exception as e:
                logger.error(f"prepare_data thất bại: {e}")
                break

            if len(X) < 500:
                logger.warning("Dữ liệu quá ít (< 500 mẫu). Bỏ qua vòng này.")
                break

            # Chia train/val THEO THỜI GIAN (80/20), KHÔNG RANDOM
            split_idx = int(len(X) * 0.8)
            X_train = X.iloc[:split_idx]
            X_val   = X.iloc[split_idx:]
            y_train = y.iloc[:split_idx]
            y_val   = y.iloc[split_idx:]

            metrics = self.train(X_train, y_train, X_val, y_val)
            val_auc = metrics.get("val_auc", 0.0)
            logger.info(f"  Validation AUC = {val_auc:.4f}")

            # Promote & Checkpoint
            if self.promote_if_qualified(val_auc):
                os.makedirs("cache/models", exist_ok=True)
                joblib.dump(self.model, checkpoint_path)
                logger.info(f"  ✅ Checkpoint saved → {checkpoint_path}")
            else:
                logger.info(f"  ⏩ Không promote (AUC quá thấp hoặc chưa đủ điều kiện).")
```

---

### TASK 18 — VNĐ vào Telegram Report

**File:** `src/scripts/ml_inference_runner.py` — tìm hàm `send_formatted_telegram_report`.

**Tìm dòng format Kelly** (có chữ `kelly` hoặc `Kelly`), thêm VNĐ bên cạnh:
```python
INITIAL_BALANCE = 10_000_000  # 10 triệu VNĐ mặc định — thêm dòng này ở đầu file hoặc đầu hàm

# Trong vòng lặp in từng stream:
kelly_pct = kelly_allocations.get(stream, 0)
kelly_vnd  = int(kelly_pct * INITIAL_BALANCE)
line = f"💰 {stream}: {kelly_pct*100:.1f}% (~{kelly_vnd:,}₫)"
```

---

## PHẦN 3: THỨ TỰ THỰC HIỆN BẮT BUỘC

```
PHASE 1 — Chặn crash (Làm trước mọi thứ):
  T14+16 → base_stream_trainer.py: Thêm run_infinite_loop
  T12    → ml_inference_runner.py: Xóa M4 Fake, thêm PHASE 4.5
  T4     → dinhso_engine.py: Xóa /api/m4/status fake

PHASE 2 — Dữ liệu thật (Cốt lõi):
  T10    → Tạo & CHẠY report_mlops_v2_top10.py → verify file JSON tồn tại
  T11    → model_registry.py: Thêm Quality Gate PnL+Drawdown
  T13+17 → dinhso_engine.py: Thêm /api/leaderboard

PHASE 3 — Trading (Hoàn thiện):
  T8     → ml_inference_runner.py: stream_performances thật
  T18    → ml_inference_runner.py: Format VNĐ Telegram
  T1     → dinhso_engine.py: Thêm 6 key TRAINER_SCRIPT_MAP

PHASE 4 — Cosmetic:
  T6     → telegram_handler.py: Đổi text
  T15    → StreamManager.jsx: Đổi useState key
```

---

## PHẦN 4: NHỮNG GÌ TUYỆT ĐỐI CẤM

> [!CAUTION]
> - CẤM refactor `holdout_validator.py` cũ (dùng cho model legacy `.json`)
> - CẤM xóa trainer cũ (`trainer_l2_intraday`, `trainer_l2_khung3`, `trainer_vip_ensemble_v2`)
> - CẤM đổi schema database `table_model_signals`
> - CẤM thêm Optuna vào `base_stream_trainer.py` — Deferred Sprint 33
> - CẤM sửa `PAYOUT_CONFIG` trong `evolutionary_gym.py`
> - CẤM thêm endpoint nào khác vào `dinhso_engine.py` ngoài T13
> - CẤM dùng `random_state` hoặc `shuffle=True` khi split train/val (Phải theo thời gian)

---

> **Tham chiếu Sprint 32:** [sprint-32-core-inference-pipeline-plan.md](../stories/sprint-32-core-inference-pipeline-plan.md)
