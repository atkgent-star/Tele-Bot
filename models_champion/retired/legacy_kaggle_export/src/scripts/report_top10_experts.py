import os
import sys
import io
import glob
import json
import pandas as pd
import xgboost as xgb
from datetime import datetime
from src.strategy.feature_engineer import FeatureEngineer

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def adapt_dmatrix_for_model(X: pd.DataFrame, model: xgb.Booster) -> xgb.DMatrix:
    if not model: return None
    expected_features = model.feature_names
    if not expected_features: return xgb.DMatrix(X)
    X_adapted = X.copy()
    rename_map = {
        'is_lo_roi': 'is_drop', 'lo_roi_count': 'drop_count', 
        'lo_hits': 'match_2_hits', 'lo_hits_next_3_days': 'match_2_hits_next_3_days', 
        'is_de': 'is_top_2'
    }
    for old_col, new_col in rename_map.items():
        if new_col in X_adapted.columns: 
            X_adapted[old_col] = X_adapted[new_col]
            
    final_cols = []
    for col in expected_features:
        if col in X_adapted.columns: 
            final_cols.append(X_adapted[col])
        else: 
            final_cols.append(pd.Series(0, index=X_adapted.index, name=col))
    
    X_final = pd.concat(final_cols, axis=1)
    return xgb.DMatrix(X_final)

def main():
    print("="*70)
    print("🚀 ĐANG KHỞI TẠO BÁO CÁO TOP 10 CHUYÊN GIA AI (CHAMPIONS)...")
    print("="*70)
    
    fe = FeatureEngineer()
    
    print("⏳ Đang nạp cấu trúc Feature Matrix...")
    df_raw = fe.build_dataset(region_code="MB", use_cache=True)
    X_raw = df_raw.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner'], errors='ignore')
    X_train_cols = pd.get_dummies(X_raw).columns

    target_date = datetime.now().strftime('%Y-%m-%d')
    print(f"⏳ Đang chuẩn bị dữ liệu Inference cho ngày hôm nay ({target_date})...")
    df_infer = fe.build_dataset(region_code="MB", mode="inference", use_cache=True)
    
    if df_infer.empty:
        print("❌ Lỗi: Không có dữ liệu Inference. Vui lòng chạy bulk_scrape và astro_aggregator trước.")
        return
        
    target_date = datetime.now().strftime('%Y-%m-%d')
    if target_date in df_infer['date'].values:
        infer_date = target_date
    else:
        infer_date = df_infer['date'].max()

    X_infer_raw = df_infer.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference'], errors='ignore')
    X_infer = pd.get_dummies(X_infer_raw)
    X_infer = X_infer.reindex(columns=X_train_cols, fill_value=0)

    df_infer_today = df_infer[df_infer['date'] == infer_date].copy()
    X_infer_today = X_infer.loc[df_infer_today.index]

    print("📥 Đang quét thư mục models_champion...")
    model_files = glob.glob("models_champion/*_win_*.json")
    models_info_dict = {}
    
    for f in model_files:
        if "allocation_rules" in f: continue
        try:
            pnl_str = f.split("_win_")[-1].replace(".json", "")
            test_pnl = int(pnl_str)
            parts = os.path.basename(f).split('_')
            champ_id = parts[1]
            
            # Đọc holdout report để lấy Vốn thực tế (Holdout Bets) và Holdout PnL
            holdout_file = f"models_champion/champion_{champ_id}_holdout_report.json"
            holdout_bets = 0
            holdout_pnl = 0
            if os.path.exists(holdout_file):
                with open(holdout_file, 'r', encoding='utf-8') as hf:
                    h_data = json.load(hf)
                    holdout_bets = h_data.get("holdout_bets", 0)
                    holdout_pnl = h_data.get("holdout_pnl", 0)
                    # Nếu PnL của file model không khớp với model_path trong holdout, bỏ qua
                    model_path = h_data.get("model_path", "")
                    if str(test_pnl) not in model_path:
                        continue
            
            capital_spent = holdout_bets * 23000  # 1 điểm Match MB = 23,000 đ
            
            models_info_dict[champ_id] = {
                'file': f, 
                'pnl': test_pnl, 
                'holdout_pnl': holdout_pnl,
                'capital_spent': capital_spent,
                'champ_id': champ_id
            }
        except Exception as e:
            continue
            
    models_info = list(models_info_dict.values())
    models_info = sorted(models_info, key=lambda x: x['pnl'], reverse=True)[:10]

    report_lines = []
    report_lines.append(f"## 🏆 BÁO CÁO TOP 10 CHUYÊN GIA AI CHO NGÀY {infer_date}\n")
    report_lines.append("| Hạng | Tên Chuyên gia | Lãi Backtest (1 năm) | Vốn Thực Tế | Lãi Thực Chiến (Holdout) | Số chốt | Độ tự tin | Point | Quyết định |")
    report_lines.append("|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|")

    print(f"⚡ Đang chạy dự báo cho {len(models_info)} models vô địch...")
    
    json_data = []
    
    for idx, info in enumerate(models_info):
        model = xgb.Booster()
        model.load_model(info['file'])
        
        preds = model.predict(adapt_dmatrix_for_model(X_infer_today, model))
        df_infer_today['proba'] = preds
        
        # Lấy top 3 số có xác suất cao nhất
        top3 = df_infer_today.sort_values(by='proba', ascending=False).head(3)
        
        nums_list = []
        probas_list = []
        point_list = []
        max_proba = top3['proba'].max()
        
        for _, r in top3.iterrows():
            num = int(r['number'])
            proba = r['proba']
            
            nums_list.append(f"**{num:02d}**")
            probas_list.append(f"{proba:.1%}")
            
            # Tính toán phân bổ vốn (Point)
            if proba >= 0.33:
                diem = int(proba * 100)
                point_list.append(f"{diem}")
            else:
                point_list.append("0")
                
        nums_str = "<br>".join(nums_list)
        probas_str = "<br>".join(probas_list)
        point_str = "<br>".join(point_list)
        
        # Đánh giá quyết định dựa trên max proba
        decision = "🟢 **Allocate**" if max_proba >= 0.33 else "⚪ QUAN SÁT"
        
        pnl_fmt = f"{info['pnl']:,.0f} đ"
        capital_fmt = f"{info['capital_spent']:,.0f} đ"
        holdout_pnl_fmt = f"{info['holdout_pnl']:,.0f} đ"
        model_name = os.path.basename(info['file']).replace('_MB_xgb_vip_ensemble_', '_').replace('.json', '')
        
        report_lines.append(f"| {idx+1} | `{model_name}` | {pnl_fmt} | {capital_fmt} | {holdout_pnl_fmt} | {nums_str} | {probas_str} | {point_str} | {decision} |")
        
        json_data.append({
            "rank": idx + 1,
            "name": model_name,
            "region": "MB",
            "win_rate": 0, # Tạm để 0 vì chưa xử lý hàm get holdout_win_rate nếu không có trong info
            "net_pnl": info['pnl'],
            "max_drawdown": 0, # Tạm để 0
            "numbers": [int(r['number']) for _, r in top3.iterrows()],
            "probas": [round(float(r['proba']), 4) for _, r in top3.iterrows()]
        })

    # Cập nhật Win Rate & Drawdown từ file holdout report
    for item in json_data:
        holdout_file = f"models_champion/champion_{models_info[item['rank']-1]['champ_id']}_holdout_report.json"
        if os.path.exists(holdout_file):
            try:
                with open(holdout_file, 'r', encoding='utf-8') as hf:
                    h_data = json.load(hf)
                    item['win_rate'] = h_data.get("holdout_win_rate", 0)
                    item['max_drawdown'] = h_data.get("holdout_max_dd", 0)
            except: pass

    # In ra terminal và lưu vào file markdown
    final_report = "\n".join(report_lines)
    print("\n" + final_report + "\n")
    
    report_path = f"docs/reports/top10_experts_{infer_date}.md"
    os.makedirs("docs/reports", exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as out:
        out.write(final_report)
        
    json_path = "docs/reports/top10_experts_latest.json"
    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump({"date": infer_date, "champions": json_data}, jf, ensure_ascii=False, indent=2)
        
    print(f"✅ Báo cáo đã được lưu tại: {report_path}")
    print(f"✅ JSON Data cho Web Dashboard được lưu tại: {json_path}")

if __name__ == "__main__":
    main()
