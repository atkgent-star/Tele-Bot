import os
import sys
sys.path.insert(0, os.path.abspath("."))
import glob
import json
import math
import itertools
import numpy as np
import pandas as pd
import xgboost as xgb
from datetime import datetime
from src.strategy.feature_engineer import FeatureEngineer
from src.config.gene_schema import INITIAL_BANKROLL

# Setup encoding
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

PAYOUT_MAP = {
    "MB": {
        "match2": (23.0, 80.0),
        "match3": (23.0, 400.0),
        "top2": (1.0, 70.0),
        "top3": (1.0, 400.0),
        "combo2": (1.0, 15.0),  # Combo 2: 1 pay 15 (payout chuẩn)
        "combo3": (1.0, 50.0),  # Combo 3: 1 pay 50
    },

    "MT": {
        "match2": (18.0, 80.0),
        "match3": (18.0, 400.0),
        "top2": (1.0, 70.0),
        "top3": (1.0, 400.0),
        "combo2": (1.0, 28.0),
        "combo3": (1.0, 140.0),
    },
    "MN": {
        "match2": (16.0, 80.0),
        "match3": (16.0, 400.0),
        "top2": (1.0, 70.0),
        "top3": (1.0, 400.0),
        "combo2": (1.0, 28.0),
        "combo3": (1.0, 140.0),
    }
}

def detect_stream(filename: str) -> str:
    fn = filename.lower()
    for s in ["combo2", "combo3", "match2", "match3", "top2", "top3"]:
        if s in fn:
            return s
    return "match2"

def detect_region(filename: str) -> str:
    fn = filename.upper()
    for r in ["MB", "MT", "MN"]:
        if fn.startswith(r) or f"_{r}_" in fn:
            return r
    return "MB"

def get_target_col(stream: str) -> str:
    if "match2" in stream: return "match_2_hits"
    if "match3" in stream: return "match3_hits"
    if "top2" in stream: return "is_top_2"
    if "top3" in stream: return "is_top3"
    if "combo2" in stream: return "match_2_hits"
    if "combo3" in stream: return "match_2_hits"
    return "match_2_hits"

def load_model(path: str):
    try:
        if path.endswith(".pkl"):
            from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
            return HierarchicalWrapper.load_bundle(path)
        else:
            model = xgb.Booster()
            model.load_model(path)
            return model
    except Exception as e:
        print(f"⚠️ Lỗi load model {path}: {e}")
        return None

def main():
    print("="*70)
    print("🚀 BẮT ĐẦU TÍNH TOÁN LẠI TOÀN BỘ SỐ LIỆU HOLDOUT 5 NĂM THEO ĐÚNG GENE ML")
    print("="*70)

    fe = FeatureEngineer()
    print("⏳ Đang tải toàn bộ dữ liệu lịch sử Feature Matrix (MB)...")
    df_full = fe.build_dataset(region_code="MB", use_cache=True)
    if df_full.empty:
        print("❌ Lỗi: Không có dữ liệu dataset.")
        return

    # Lấy 20% cuối cùng làm Holdout OOS (hoặc toàn bộ test phase)
    split_idx = int(len(df_full) * 0.8)
    df_oos = df_full.iloc[split_idx:].copy().reset_index(drop=True)
    dates_oos = sorted(df_oos['date'].unique())
    print(f"📦 Dữ liệu OOS Holdout: {len(df_oos):,} dòng từ {dates_oos[0]} đến {dates_oos[-1]} ({len(dates_oos)} ngày)")

    import sys
    filter_pattern = None
    if len(sys.argv) > 1:
        if sys.argv[1] == "--filter" and len(sys.argv) > 2:
            filter_pattern = sys.argv[2]
        elif not sys.argv[1].startswith("--"):
            filter_pattern = sys.argv[1]

    # Tìm tất cả models trong models_champion
    all_champions = []
    for f in glob.glob("models_champion/*_threshold.json"):
        if filter_pattern and filter_pattern not in f:
            continue
        base_name = f.replace("_threshold.json", "")
        # Model path
        m_path = None
        for ext in [".json", ".pkl", ".joblib"]:
            if os.path.exists(f"{base_name}{ext}"):
                m_path = f"{base_name}{ext}"
                break
        if m_path:
            all_champions.append((f, m_path, base_name))

    print(f"🔍 Tìm thấy {len(all_champions)} Champion models cần tính toán lại... (filter={filter_pattern})")

    for th_file, m_path, base in all_champions:
        champ_name = os.path.basename(base)
        print(f"\n⚡ Đang tính toán: {champ_name}...")
        
        try:
            with open(th_file, "r", encoding="utf-8") as tf:
                th_data = json.load(tf)
        except Exception as e:
            print(f"  ❌ Lỗi đọc threshold JSON: {e}")
            continue

        gene = th_data.get("best_gene", {})
        if not gene:
            gene = {
                "thr_pct": th_data.get("threshold_pct", 93),
                "kelly_fraction": th_data.get("kelly_fraction", 0.05),
                "max_dd_limit": th_data.get("max_dd_limit", 0.35),
                "max_l_streak_limit": th_data.get("max_l_streak_limit", 30)
            }

        stream = detect_stream(champ_name)
        region = detect_region(champ_name)
        cost, win_payout = PAYOUT_MAP.get(region, {}).get(stream, (23.0, 80.0))
        target_col = get_target_col(stream)

        # Khôi phục đúng Gene ML & Giải mã thr_pct
        from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
        raw_thr = gene.get("thr_pct", gene.get("threshold_pct", 93))
        thr_pct = float(resolve_effective_thr_pct(raw_thr, stream))

        # B4 FIX: Tôn trọng 100% Gene ML đã tìm được (kể cả thr_pct >= 98%), không tự ý clip về 95%
        print(f"  🧬 Stream {stream}: Sử dụng Gene ML chính xác thr_pct={thr_pct}%.")

        kelly_frac = float(gene.get("kelly_fraction", 0.05))
        if kelly_frac <= 0:
            kelly_frac = 0.05
            gene["kelly_fraction"] = 0.05

        # Load Model
        model = load_model(m_path)
        if model is None:
            continue

        # Load Encode Maps
        encode_maps = None
        map_file = f"{base}_encode_maps.json"
        if os.path.exists(map_file):
            try:
                with open(map_file, "r", encoding="utf-8") as mf:
                    encode_maps = json.load(mf)
            except Exception:
                pass

        is_3d_sniper = ("m4_top2" in champ_name.lower() or "top2_sniper" in champ_name.lower())
        df_eval_3d = None

        if is_3d_sniper:
            print(f"  🎯 [M4 SNIPER] Tải 3D Feature Matrix OOS từ {dates_oos[0]}...")
            df_oos_3d = fe.build_3digit_dataset(start_date=dates_oos[0], region_code=region, mode="train", use_cache=True)
            if not df_oos_3d.empty:
                meta_cols_3d = ['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference', 'number_3d', 'center', 'last2', 'is_top_3', 'match_3_hits']
                X_3d_df = df_oos_3d.drop(columns=[c for c in meta_cols_3d if c in df_oos_3d.columns], errors='ignore').copy()
                if encode_maps:
                    for col, mapping in encode_maps.items():
                        if col in X_3d_df.columns:
                            X_3d_df[col] = X_3d_df[col].astype(str).map(mapping).fillna(-1).astype(int)
                unmapped_3d = X_3d_df.select_dtypes(include=['object', 'category']).columns.tolist()
                for col in unmapped_3d:
                    val_map = {v: i for i, v in enumerate(sorted(X_3d_df[col].astype(str).unique()))}
                    X_3d_df[col] = X_3d_df[col].astype(str).map(val_map).fillna(-1)
                try:
                    X_3d_df = X_3d_df.astype(float)
                except Exception:
                    X_3d_df = pd.get_dummies(X_3d_df).astype(float)

                try:
                    if hasattr(model, 'feature_names') and model.feature_names:
                        expected_3d = model.feature_names
                        for col in expected_3d:
                            if col not in X_3d_df.columns: X_3d_df[col] = 0.0
                        dmat_3d = xgb.DMatrix(X_3d_df[expected_3d])
                        preds_3d = model.predict(dmat_3d)
                    elif hasattr(model, 'predict_proba'):
                        feats_3d = getattr(model, "feature_names_in_", None)
                        if feats_3d is not None:
                            for m in feats_3d:
                                if m not in X_3d_df.columns: X_3d_df[m] = 0.0
                            X_in_3d = X_3d_df[list(feats_3d)]
                        else:
                            X_in_3d = X_3d_df
                        probs_3d = model.predict_proba(X_in_3d)
                        preds_3d = probs_3d[:, 1] if probs_3d.ndim == 2 else probs_3d
                    else:
                        dmat_3d = xgb.DMatrix(X_3d_df)
                        preds_3d = model.predict(dmat_3d)
                    
                    df_eval_3d = df_oos_3d[['date', 'number_3d']].copy()
                    df_eval_3d['proba'] = preds_3d
                    print(f"  ✅ [M4 SNIPER] Hoàn thành 3D Inference: {len(preds_3d):,} rows.")
                except Exception as e_3d:
                    print(f"  ❌ Lỗi 3D inference cho {champ_name}: {e_3d}")
                    df_eval_3d = None

        meta_cols = ['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference', 'number_3d', 'center', 'last2', 'is_top3', 'match3_hits']
        X_df = df_oos.drop(columns=[c for c in meta_cols if c in df_oos.columns], errors='ignore').copy()

        if encode_maps:
            for col, mapping in encode_maps.items():
                if col in X_df.columns:
                    X_df[col] = X_df[col].astype(str).map(mapping).fillna(-1).astype(int)

        unmapped = X_df.select_dtypes(include=['object', 'category']).columns.tolist()
        for col in unmapped:
            val_map = {v: i for i, v in enumerate(sorted(X_df[col].astype(str).unique()))}
            X_df[col] = X_df[col].astype(str).map(val_map).fillna(-1)

        try:
            X_df = X_df.astype(float)
        except Exception:
            X_df = pd.get_dummies(X_df).astype(float)

        numbers_list = df_oos['number'].values if 'number' in df_oos.columns else list(range(len(df_oos)))

        # Predict cho 2D nếu không phải 3D sniper hoặc 3D gặp sự cố
        preds = None
        if not (is_3d_sniper and df_eval_3d is not None):
            try:
                if hasattr(model, 'predict_proba'):
                    if hasattr(model, 'set_predict_context'):
                        model.set_predict_context(np.array(numbers_list, dtype=int))
                    feats = getattr(model, "feature_names_in_", None)
                    X_in = X_df.copy()
                    if feats is not None:
                        for m in feats:
                            if m not in X_in.columns: X_in[m] = 0.0
                        X_in = X_in[list(feats)]
                    probs = model.predict_proba(X_in)
                    preds = probs[:, 1] if probs.ndim == 2 else probs
                elif hasattr(model, 'feature_names') and model.feature_names:
                    expected = model.feature_names
                    X_in = X_df.copy()
                    for col in expected:
                        if col not in X_in.columns: X_in[col] = 0.0
                    dmat = xgb.DMatrix(X_in[expected])
                    preds = model.predict(dmat)
                else:
                    dmat = xgb.DMatrix(X_df)
                    preds = model.predict(dmat)
            except Exception as e:
                print(f"  ❌ Lỗi inference {champ_name}: {e}")
                continue

        df_eval = df_oos.copy()
        if preds is not None:
            df_eval['proba'] = preds

        # Group by Date and Evaluate
        oos_trades_log = []
        equity_curve = []
        daily_results = {}

        bankroll = INITIAL_BANKROLL
        peak_bankroll = bankroll
        max_dd_seen = 0.0
        max_win_streak = 0
        max_lose_streak = 0
        curr_win = 0
        curr_lose = 0
        last_win_date = "N/A"

        total_bets = 0
        total_hits = 0
        total_pnl = 0.0

        is_combo = "combo" in stream
        n_combo = 2 if "combo2" in stream else (3 if "combo3" in stream else 0)

        for d in dates_oos:
            if is_3d_sniper and df_eval_3d is not None:
                # --- Nhánh 3D Sniper: Gộp qua Top2Marginalizer (1000 số -> 100 số) ---
                day_3d_mask = df_eval_3d['date'] == d
                day_3d = df_eval_3d[day_3d_mask]
                if day_3d.empty:
                    continue

                from src.strategy.top2_marginalizer import Top2Marginalizer
                _marginalizer = Top2Marginalizer()
                _temp_df = pd.DataFrame({
                    "last2": [f"{int(n)%100:02d}" for n in day_3d['number_3d'].values],
                    "proba": day_3d['proba'].values
                })
                _preds_100 = _marginalizer.marginalize(_temp_df, proba_col="proba", last2_col="last2", method="noisy_or")

                day_preds = np.array([item[1] for item in _preds_100])
                thr_val = float(np.percentile(day_preds, thr_pct))

                if thr_val <= 0:
                    selected_items = [_preds_100[0]]
                else:
                    selected_items = [item for item in _preds_100 if item[1] >= thr_val]

                # Lấy số Hit Top 2 hôm đó (2 số cuối giải ĐB) từ 2D df_oos
                day_win_2d = df_eval[df_eval['date'] == d]
                winners_today = set(day_win_2d[day_win_2d['is_top_2'] == 1]['number'].values) if 'is_top_2' in day_win_2d.columns else set()

                day_bets = len(selected_items)
                day_hits = 0
                day_pnl = 0.0

                if day_bets > 0:
                    for num_str, prob in selected_items:
                        num_int = int(num_str)
                        hit_bool = num_int in winners_today
                        if hit_bool:
                            day_hits += 1
                            total_hits += 1

                        total_bets += 1
                        item_pnl = (win_payout * 1.0) - cost if hit_bool else -cost
                        day_pnl += item_pnl

                        oos_trades_log.append({
                            "date": str(d),
                            "number": num_int,
                            "fold_id": 1,
                            "proba": round(float(prob), 4),
                            "threshold": round(thr_val, 4),
                            "allocated": True,
                            "hit": hit_bool,
                            "pnl": int(item_pnl),
                            "bankroll_before": round(bankroll, 1),
                            "bankroll_after": round(bankroll + item_pnl, 1),
                            "drawdown_pct": round(max_dd_seen, 4)
                        })

            else:
                day_mask = df_eval['date'] == d
                day_df = df_eval[day_mask]
                if day_df.empty:
                    continue

                day_preds = day_df['proba'].values
                thr_val = float(np.percentile(day_preds, thr_pct))
                
                # Chọn các số vượt ngưỡng
                if thr_val <= 0:
                    selected_rows = day_df.sort_values(by='proba', ascending=False).head(1)
                else:
                    selected_rows = day_df[day_df['proba'] >= thr_val]

                n_selected = len(selected_rows)
                day_pnl = 0.0
                day_bets = 0
                day_hits = 0

                if is_combo and n_combo > 0:
                    if n_selected >= n_combo:
                        possible_combos = math.comb(n_selected, n_combo)
                        day_bets = possible_combos
                        total_bets += possible_combos

                        hit_counts = [int(r.get(target_col, 0)) for _, r in selected_rows.iterrows()]
                        valid_hits = [h for h in hit_counts if h > 0]

                        winning_combos = (
                            sum(min(sub) for sub in itertools.combinations(valid_hits, n_combo))
                            if len(valid_hits) >= n_combo else 0
                        )
                        day_hits = winning_combos
                        total_hits += winning_combos

                        day_cost = possible_combos * cost
                        day_revenue = winning_combos * win_payout
                        day_pnl = day_revenue - day_cost

                        for idx, (_, r) in enumerate(selected_rows.iterrows()):
                            num = int(r.get('number', 0))
                            prob = float(r['proba'])
                            hit_val = int(r.get(target_col, 0))
                            item_pnl = int(day_pnl) if idx == 0 else 0
                            oos_trades_log.append({
                                "date": str(d),
                                "number": num,
                                "fold_id": 1,
                                "proba": round(prob, 4),
                                "threshold": round(thr_val, 4),
                                "allocated": True,
                                "hit": hit_val > 0,
                                "pnl": item_pnl,
                                "bankroll_before": round(bankroll, 1),
                                "bankroll_after": round(bankroll + day_pnl, 1),
                                "drawdown_pct": round(max_dd_seen, 4)
                            })
                else:
                    day_bets = n_selected
                    if day_bets > 0:
                        for _, r in selected_rows.iterrows():
                            num = int(r.get('number', 0))
                            prob = float(r['proba'])
                            
                            if target_col in r:
                                hit_val = int(r[target_col])
                                hit_bool = hit_val > 0
                                hit_count = hit_val if "match" in stream else (1 if hit_bool else 0)
                            else:
                                hit_bool = False
                                hit_count = 0

                            if hit_bool:
                                day_hits += 1
                                total_hits += 1

                            total_bets += 1

                            # PnL Flat
                            item_pnl = (win_payout * hit_count) - cost
                            day_pnl += item_pnl

                            oos_trades_log.append({
                                "date": str(d),
                                "number": num,
                                "fold_id": 1,
                                "proba": round(prob, 4),
                                "threshold": round(thr_val, 4),
                                "allocated": True,
                                "hit": hit_bool,
                                "pnl": int(item_pnl),
                                "bankroll_before": round(bankroll, 1),
                                "bankroll_after": round(bankroll + item_pnl, 1),
                                "drawdown_pct": round(max_dd_seen, 4)
                            })

            if day_bets > 0:
                total_pnl += day_pnl
                bankroll += day_pnl
                peak_bankroll = max(peak_bankroll, bankroll)
                current_dd = (peak_bankroll - bankroll) / peak_bankroll if peak_bankroll > 0 else 0.0
                max_dd_seen = max(max_dd_seen, current_dd)

                if day_pnl > 0:
                    curr_win += 1
                    max_lose_streak = max(max_lose_streak, curr_lose)
                    curr_lose = 0
                    last_win_date = str(d)
                else:
                    curr_lose += 1
                    max_win_streak = max(max_win_streak, curr_win)
                    curr_win = 0
            else:
                max_win_streak = max(max_win_streak, curr_win)
                max_lose_streak = max(max_lose_streak, curr_lose)

            equity_curve.append({
                "date": str(d),
                "cumulative_pnl": round(total_pnl, 1),
                "bets": day_bets,
                "hits": day_hits
            })


        max_win_streak = max(max_win_streak, curr_win)
        max_lose_streak = max(max_lose_streak, curr_lose)
        win_rate = round(total_hits / max(total_bets, 1) * 100, 2) if total_bets > 0 else 0.0

        print(f"  ✅ Kết quả Holdout: Lệnh={total_bets:,} | Hits={total_hits:,} | WinRate={win_rate}% | PnL={int(total_pnl):,} đ | MaxDD={max_dd_seen:.1%}")

        # Ghi đè file _oos_audit.jsonl
        actual_pnl_sum = sum(t["pnl"] for t in oos_trades_log)
        audit_file = f"{base}_oos_audit.jsonl"
        with open(audit_file, "w", encoding="utf-8") as af:
            header = {
                "_type": "AUDIT_HEADER",
                "schema_version": "v2.5_wfo",
                "n_rows_expected": len(oos_trades_log),
                "n_bets_expected": total_bets,
                "total_pnl_expected": int(round(actual_pnl_sum)),
                "stream": stream,
                "created_at": str(pd.Timestamp.now())
            }
            af.write(json.dumps(header) + "\n")
            for t in oos_trades_log:
                af.write(json.dumps(t) + "\n")


        # Ghi đè file _equity_curve.json
        eq_file = f"{base}_equity_curve.json"
        with open(eq_file, "w", encoding="utf-8") as ef:
            json.dump(equity_curve, ef, indent=2)

        # Cập nhật file _threshold.json
        th_data["threshold_pct"] = thr_pct
        th_data["best_gene"] = gene
        if is_combo:
            from src.mlops.candidate_harvester import CandidateHarvester
            th_data["thr_pct"] = gene.get("thr_pct", thr_pct)
            th_data["n_combos_target"] = CandidateHarvester._calc_n_combos_from_thr(gene.get("thr_pct", thr_pct), stream)
            th_data["is_combo"] = True
        th_data["oos_pnl"] = int(total_pnl)
        th_data["n_trades"] = total_bets
        th_data["trades"] = total_bets
        th_data["oos_trades"] = total_bets
        th_data["win_rate"] = win_rate
        th_data["max_dd"] = round(max_dd_seen, 4)
        th_data["max_win_streak"] = max_win_streak
        th_data["max_lose_streak"] = max_lose_streak
        th_data["last_win_date"] = last_win_date
        th_data["wfo_certified"] = True
        th_data["audited_at"] = str(pd.Timestamp.now())

        with open(th_file, "w", encoding="utf-8") as tf:
            json.dump(th_data, tf, indent=2)

    print("\n" + "="*70)
    print("🎉 ĐÃ HOÀN TẤT TÍNH TOÁN LẠI TOÀN BỘ 5-YEAR HOLDOUT VÀ GENE CHO TẤT CẢ CHAMPIONS!")
    print("="*70)

    # Chạy lại report_mlops_v2_top10.py để cập nhật cache/holdout_results.json cho Dashboard
    print("\n🔄 Đang cập nhật Web Dashboard (cache/holdout_results.json)...")
    from src.scripts.report_mlops_v2_top10 import run as update_dashboard
    update_dashboard()
    print("✅ Dashboard đã được cập nhật thành công!")

if __name__ == "__main__":
    main()

