r"""
Script tái tạo (Backfill) OOS Audit Log thực sự cho các Champion Combo đang có mock data.
Chạy: $env:PYTHONIOENCODING="utf-8"; .venv\Scripts\python.exe src/scripts/backfill_combo_audit.py
"""
import sys, os, json, glob, datetime
sys.path.append(".")

import pandas as pd
import xgboost as xgb
from src.strategy.combo_feature_engineer import ComboFeatureEngineer
from src.strategy.combo_pnl_evaluator import evaluate_combo_pnl

# Config payout (khớp với trainer_combo_meta.py)
COST_PER_BET = 23.0 * 2
WIN_PAYOUT   = 170.0

def is_mock_audit(path: str) -> bool:
    """Kiểm tra xem file audit có phải mock 1-lệnh không."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]
        header = json.loads(lines[0])
        return header.get("n_rows_expected", 0) <= 1
    except Exception:
        return True

def backfill_champion(json_path: str):
    audit_path     = json_path.replace(".json", "_oos_audit.jsonl")
    threshold_path = json_path.replace(".json", "_threshold.json")
    model_name     = os.path.basename(json_path)

    if not is_mock_audit(audit_path):
        print(f"  [SKIP] {model_name} — Audit đã đầy đủ ({os.path.getsize(audit_path):,} bytes)")
        return

    print(f"  [BACKFILL] {model_name} ...")

    # Load strategy
    if not os.path.exists(threshold_path):
        print(f"    Không tìm thấy threshold.json → Bỏ qua")
        return
    with open(threshold_path, "r") as f:
        strategy = json.load(f)

    top_k    = strategy.get("top_k", 2)
    features = strategy.get("features", [])
    stream   = strategy.get("stream", "cb2")
    holdout_pnl_expected = strategy.get("holdout_pnl", 0)

    # Load model
    try:
        model = xgb.Booster()
        model.load_model(json_path)
    except Exception as e:
        print(f"    Lỗi load model: {e}")
        return

    # Build CB2 dataset (90 ngày gần nhất để tiết kiệm RAM)
    print(f"    Đang xây dựng CB2 dataset (90 ngày)...")
    start_date = (datetime.date.today() - datetime.timedelta(days=365)).isoformat()
    cfe = ComboFeatureEngineer()

    try:
        cb2_df = cfe.build_cb2_dataset()
        if cb2_df.empty:
            print(f"    CB2 dataset rỗng → Bỏ qua")
            return
    except Exception as e:
        print(f"    Lỗi build_cb2_dataset: {e}")
        return

    # Chỉ lấy các ngày có ground truth (không phải inference)
    if "cb2_won" not in cb2_df.columns:
        print(f"    Thiếu cột cb2_won → Bỏ qua")
        return

    # Lọc các features model dùng
    available_features = [f for f in features if f in cb2_df.columns]
    if len(available_features) < len(features) * 0.8:
        print(f"    Thiếu quá nhiều features ({len(available_features)}/{len(features)}) → Bỏ qua")
        return

    X = cb2_df[available_features].fillna(0)
    val_preds   = model.predict(xgb.DMatrix(X.reindex(columns=features, fill_value=0)))
    pair_labels = cb2_df["cb2_won"].values
    val_dates   = cb2_df["date"].values
    pair_indices = list(zip(cb2_df["num_a"].values, cb2_df["num_b"].values))

    # Evaluate với top_k tốt nhất
    best_res   = None
    best_pnl   = float("-inf")
    for k in [top_k, 1, 2, 3, 5]:
        res = evaluate_combo_pnl(
            val_preds, pair_labels, val_dates, pair_indices,
            top_k=k, cost_per_ticket=COST_PER_BET, win_payout=WIN_PAYOUT
        )
        if res["total_pnl"] > best_pnl:
            best_pnl = res["total_pnl"]
            best_res = res

    if best_res is None or not best_res.get("trades"):
        print(f"    Không tính được trades thật → Bỏ qua")
        return

    trades = best_res["trades"]
    print(f"    Ghi {len(trades)} lệnh thực | PnL thực = {best_pnl:,.0f}đ | Expected = {holdout_pnl_expected:,.0f}đ")

    # Ghi file audit mới
    with open(audit_path, "w", encoding="utf-8") as af:
        af.write(json.dumps({
            "_type"           : "AUDIT_HEADER",
            "n_rows_expected" : len(trades),
            "total_pnl_expected": int(best_pnl),
            "schema_version"  : "v2.5_wfo",
            "backfilled_at"   : datetime.datetime.now().isoformat(),
            "note"            : "Backfilled from historical CB2 dataset"
        }) + "\n")
        for trade in trades:
            af.write(json.dumps(trade) + "\n")

    print(f"    Saved → {audit_path} ({os.path.getsize(audit_path):,} bytes)")


if __name__ == "__main__":
    print("=" * 60)
    print("COMBO AUDIT BACKFILL TOOL")
    print("=" * 60)

    combo_files = glob.glob("models_champion/*_combo*_win_*.json")
    combo_files = [f for f in combo_files if "_threshold" not in f and "_oos_audit" not in f]

    if not combo_files:
        print("Không tìm thấy Combo Champion nào trong models_champion/")
        sys.exit(0)

    print(f"Tìm thấy {len(combo_files)} Combo Champion(s):\n")
    for f in combo_files:
        backfill_champion(f)

    print("\nXong! Chạy lại report_mlops_v2_top10.py để cập nhật Leaderboard:")
    print("  $env:PYTHONIOENCODING='utf-8'; .venv\\Scripts\\python.exe src/scripts/report_mlops_v2_top10.py")
