import os
import sys
import io
import glob
import json
import numpy as np
import pandas as pd
import xgboost as xgb
from datetime import datetime
from src.strategy.feature_engineer import FeatureEngineer

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def load_champion_model(model_path: str):
    """Nạp file model Champion (hỗ trợ .json, .pkl bundle, .joblib)."""
    if not os.path.exists(model_path):
        return None
    try:
        if model_path.endswith(".pkl") or model_path.endswith(".joblib"):
            from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
            import joblib
            try:
                return HierarchicalWrapper.load_bundle(model_path)
            except Exception:
                return joblib.load(model_path)
        else:
            model = xgb.Booster()
            model.load_model(model_path)
            return model
    except Exception as e:
        print(f"⚠️ Không thể load model {model_path}: {e}")
        return None

def apply_encoding_and_align(X: pd.DataFrame, model, model_base_name: str) -> pd.DataFrame:
    """Áp dụng encode_maps và căn chỉnh features khớp với model."""
    X_adapted = X.copy()
    
    # 1. Tìm và áp dụng _encode_maps.json nếu có
    map_files = glob.glob(f"models_champion/*{model_base_name}*_encode_maps.json")
    if map_files:
        try:
            with open(map_files[0], "r", encoding="utf-8") as mf:
                encode_maps = json.load(mf)
            for col, mapping in encode_maps.items():
                if col in X_adapted.columns:
                    X_adapted[col] = X_adapted[col].astype(str).map(mapping).fillna(-1).astype(int)
        except Exception:
            pass

    # 2. Fallback encode cho bất kỳ cột object/category nào còn sót
    unmapped = X_adapted.select_dtypes(include=['object', 'category']).columns.tolist()
    for col in unmapped:
        val_map = {v: i for i, v in enumerate(sorted(X_adapted[col].astype(str).unique()))}
        X_adapted[col] = X_adapted[col].astype(str).map(val_map).fillna(-1)

    try:
        X_adapted = X_adapted.astype(float)
    except Exception:
        X_adapted = pd.get_dummies(X_adapted).astype(float)

    return X_adapted

def predict_probabilities(model, X_df: pd.DataFrame, numbers: list) -> np.ndarray:
    """Dự báo xác suất an toàn cho mọi loại model."""
    if hasattr(model, 'predict_proba'):
        if hasattr(model, 'set_predict_context'):
            model.set_predict_context(np.array(numbers, dtype=int))
        feats = getattr(model, "feature_names_in_", None)
        X_in = X_df.copy()
        if feats is not None:
            for m in feats:
                if m not in X_in.columns:
                    X_in[m] = 0.0
            X_in = X_in[list(feats)]
        probs = model.predict_proba(X_in)
        return probs[:, 1] if probs.ndim == 2 else probs
    elif hasattr(model, 'feature_names') and model.feature_names:
        expected = model.feature_names
        X_in = X_df.copy()
        for col in expected:
            if col not in X_in.columns:
                X_in[col] = 0.0
        dmat = xgb.DMatrix(X_in[expected])
        return model.predict(dmat)
    else:
        dmat = xgb.DMatrix(X_df)
        return model.predict(dmat)

def main():
    print("="*70)
    print("🚀 ĐANG KHỞI TẠO BÁO CÁO TOP 10 CHUYÊN GIA AI WFO (CHAMPIONS)...")
    print("="*70)

    fe = FeatureEngineer()

    target_date = datetime.now().strftime('%Y-%m-%d')
    print(f"⏳ Đang chuẩn bị dữ liệu Inference cho ngày hôm nay ({target_date})...")
    df_infer = fe.build_dataset(region_code="MB", mode="inference", use_cache=True)

    if df_infer.empty:
        print("❌ Lỗi: Không có dữ liệu Inference. Vui lòng chạy bulk_scrape trước.")
        return

    infer_date = target_date if target_date in df_infer['date'].values else df_infer['date'].max()
    df_infer_today = df_infer[df_infer['date'] == infer_date].copy()
    numbers_today = df_infer_today['number'].tolist() if 'number' in df_infer_today.columns else list(range(len(df_infer_today)))

    meta_cols = ['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference', 'number_3d', 'center', 'last2', 'is_top3', 'match3_hits']
    X_raw = df_infer_today.drop(columns=[c for c in meta_cols if c in df_infer_today.columns], errors='ignore')

    print("📥 Đang quét danh sách Swarm Champions trong models_champion/...")
    th_files = glob.glob("models_champion/*_threshold.json")
    
    champions_list = []
    for tf in th_files:
        try:
            with open(tf, "r", encoding="utf-8") as f:
                th_data = json.load(f)
            
            base_name = os.path.basename(tf).replace("_threshold.json", "")
            # Tìm file model tương ứng (.json, .pkl, .joblib)
            model_candidate = None
            for ext in [".json", ".pkl", ".joblib"]:
                m_path = os.path.join("models_champion", f"{base_name}{ext}")
                if os.path.exists(m_path):
                    model_candidate = m_path
                    break
            
            if not model_candidate:
                continue

            oos_pnl = float(th_data.get("oos_pnl", th_data.get("best_gene", {}).get("oos_pnl", 0)))
            from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
            raw_thr = th_data.get("threshold_pct", th_data.get("thr_pct", th_data.get("best_gene", {}).get("thr_pct", 95)))
            thr_pct = float(resolve_effective_thr_pct(raw_thr, base_name))
            kelly = float(th_data.get("kelly_fraction", th_data.get("best_gene", {}).get("kelly_fraction", 0.05)))
            win_rate = float(th_data.get("win_rate", th_data.get("best_gene", {}).get("win_rate", 0.0)))
            max_dd = float(th_data.get("max_dd", th_data.get("best_gene", {}).get("max_dd", 0.0)))

            champions_list.append({
                "base_name": base_name,
                "model_path": model_candidate,
                "oos_pnl": oos_pnl,
                "thr_pct": thr_pct,
                "kelly_fraction": kelly,
                "win_rate": win_rate,
                "max_dd": max_dd,
                "th_data": th_data
            })
        except Exception:
            continue

    if not champions_list:
        print("⚠️ Chưa có Champion nào trong models_champion/.")
        return

    # Sắp xếp theo OOS PnL giảm dần
    champions_list = sorted(champions_list, key=lambda x: x["oos_pnl"], reverse=True)[:10]

    report_lines = []
    report_lines.append(f"## 🏆 BÁO CÁO TOP 10 CHUYÊN GIA AI (SWARM WFO) NGÀY {infer_date}\n")
    report_lines.append("| Hạng | Chuyên gia AI | OOS PnL | WinRate | MaxDD | Ngưỡng Gene | Kelly | Số chốt | Xác suất | Quyết định |")
    report_lines.append("|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|")

    json_data = []

    for idx, champ in enumerate(champions_list):
        model = load_champion_model(champ["model_path"])
        if model is None:
            continue

        X_proc = apply_encoding_and_align(X_raw, model, champ["base_name"])
        try:
            preds = predict_probabilities(model, X_proc, numbers_today)
        except Exception as e:
            print(f"⚠️ Lỗi predict {champ['base_name']}: {e}")
            continue

        df_preds = pd.DataFrame({"number": numbers_today, "proba": preds})
        thr_pct = champ["thr_pct"]
        
        # Áp dụng threshold_pct từ Gene
        thr_val = float(np.percentile(preds, thr_pct))
        selected_df = df_preds[df_preds["proba"] >= thr_val].sort_values(by="proba", ascending=False)
        
        # Fallback an toàn nếu rỗng
        if selected_df.empty or thr_val <= 0:
            selected_df = df_preds.sort_values(by="proba", ascending=False).head(2)
        else:
            # Giới hạn tối đa 6 số đẹp nhất
            selected_df = selected_df.head(6)

        nums_str_list = [f"**{int(r['number']):02d}**" for _, r in selected_df.iterrows()]
        probas_str_list = [f"{float(r['proba']):.1%}" for _, r in selected_df.iterrows()]

        nums_cell = ", ".join(nums_str_list)
        probas_cell = ", ".join(probas_str_list)
        
        max_p = float(selected_df["proba"].max())
        decision = "🟢 **Allocate**" if champ["oos_pnl"] > 0 and max_p > 0.02 else "⚪ QUAN SÁT"

        pnl_fmt = f"{champ['oos_pnl']:+,.0f} đ"
        kelly_fmt = f"{champ['kelly_fraction']:.1%}"
        thr_fmt = f"{champ['thr_pct']}%"

        wr_val = champ['win_rate']
        if wr_val > 1.0:
            wr_fmt = f"{wr_val:.1f}%"
        elif wr_val > 0.0:
            wr_fmt = f"{wr_val*100:.1f}%"
        else:
            wr_fmt = "N/A"

        dd_val = champ['max_dd']
        if dd_val > 1.0:
            dd_fmt = f"{dd_val:.1f}%"
        elif dd_val > 0.0:
            dd_fmt = f"{dd_val*100:.1f}%"
        else:
            dd_fmt = "0.0%"



        clean_name = champ["base_name"].replace("MB_", "").replace("_champion", "")

        report_lines.append(
            f"| {idx+1} | `{clean_name}` | {pnl_fmt} | {wr_fmt} | {dd_fmt} | {thr_fmt} | {kelly_fmt} | {nums_cell} | {probas_cell} | {decision} |"
        )

        json_data.append({
            "rank": idx + 1,
            "name": clean_name,
            "region": "MB",
            "win_rate": champ["win_rate"],
            "net_pnl": champ["oos_pnl"],
            "max_drawdown": champ["max_dd"],
            "kelly_fraction": champ["kelly_fraction"],
            "threshold_pct": champ["thr_pct"],
            "numbers": [int(r["number"]) for _, r in selected_df.iterrows()],
            "probas": [round(float(r["proba"]), 4) for _, r in selected_df.iterrows()]
        })

    final_report = "\n".join(report_lines)
    print("\n" + final_report + "\n")

    report_path = f"docs/reports/top10_experts_{infer_date}.md"
    os.makedirs("docs/reports", exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as out:
        out.write(final_report)

    json_path = "docs/reports/top10_experts_latest.json"
    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump({"date": infer_date, "champions": json_data}, jf, ensure_ascii=False, indent=2)

    print(f"✅ Báo cáo WFO Top 10 đã lưu tại: {report_path}")
    print(f"✅ JSON Data cho Web Dashboard đã lưu tại: {json_path}")

if __name__ == "__main__":
    main()
