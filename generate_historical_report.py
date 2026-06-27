import os, glob, json
import pandas as pd
import xgboost as xgb

from src.strategy.feature_engineer import FeatureEngineer

html_content = '''
<html>
<head>
    <meta charset="utf-8">
    <title>Báo Cáo Thành Quả Chuyên Gia AI (1/6 - 11/6)</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; }
        h1, h2 { color: #2c3e50; }
        table { border-collapse: collapse; width: 100%; margin-bottom: 30px; font-size: 14px; }
        th, td { border: 1px solid #ddd; padding: 8px; text-align: center; }
        th { background-color: #34495e; color: white; }
        tr:nth-child(even) { background-color: #f2f2f2; }
        .win { color: green; font-weight: bold; }
        .loss { color: red; }
    </style>
</head>
<body>
    <h1>📊 Báo Cáo Quyết Định Đầu Tư Từ 01/06/2026 - Hôm Nay</h1>
    <p><b>Vốn thực tế ban đầu:</b> 10,000,000 VNĐ cho mỗi luồng. (Đối với Ensemble, 1 điểm cược quy đổi = 23,000 VNĐ / lô).</p>
'''

def adapt_dmatrix(X, model):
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
    return xgb.DMatrix(pd.concat(final_cols, axis=1))

def log_status(msg):
    with open('status.log', 'a', encoding='utf-8') as f:
        f.write(msg + '\n')

def generate_report():
    global html_content
    log_status('Start generating report...')
    fe = FeatureEngineer()
    log_status('Building dataset...')
    # Lấy cả tập Train (Quá khứ) và Inference (Hôm nay chưa có KQ)
    df_train = fe.build_dataset(region_code='MB', mode='train', use_cache=False)
    df_infer = fe.build_dataset(region_code='MB', mode='inference', use_cache=False)
    df_raw = pd.concat([df_train, df_infer]).drop_duplicates(subset=['date', 'number'])
    log_status(f'Dataset built. Rows: {len(df_raw)}')
    
    # Lọc từ 1/6 đến 11/6
    df_target = df_raw[(df_raw['date'] >= '2026-06-01') & (df_raw['date'] <= '2026-06-11')].copy()
    if df_target.empty:
        print('Không có data trong khoảng này.')
        return
        
    dates = sorted(df_target['date'].unique())
    X_raw = df_target.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference'], errors='ignore')
    X_infer_all = pd.get_dummies(X_raw)
    
    # Train cols (dùng 1 model để lấy cột gốc)
    train_cols_ref = pd.get_dummies(df_train.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference'], errors='ignore')).columns
    X_infer_all = X_infer_all.reindex(columns=train_cols_ref, fill_value=0)

    modules = {
        'Mô hình VIP Ensemble (Phân Bổ Vốn Động)': 'models/*vip_ensemble_win_*.json',
        'Tín Hiệu Trung Hạn (Nắm giữ 3 phiên)': 'models/*khung3_win_*.json',
        'Tín Hiệu Phái Sinh Intraday': 'models/*top_2_intraday_win_*.json'
    }
    
    for mod_name, mod_pattern in modules.items():
        html_content += f'<h2>Module: {mod_name}</h2>'
        
        files = glob.glob(mod_pattern)
        models_info = []
        for f in files:
            try:
                pnl = int(os.path.basename(f).split('_win_')[-1].replace('.json',''))
                models_info.append((pnl, f))
            except: pass
        
        top10 = sorted(models_info, key=lambda x: x[0], reverse=True)[:5] # Lấy top 5 cho HTML đỡ dài
        if not top10:
            html_content += '<p>Không có model nào.</p>'
            continue
            
        for rank, (pnl, f_path) in enumerate(top10):
            model_name = os.path.basename(f_path)
            html_content += f'<h3>Top {rank+1}: {model_name} (PnL Test: {pnl:,} đ)</h3>'
            
            # Load model
            model = xgb.Booster()
            model.load_model(f_path)
            
            # Khởi tạo mặc định
            tier3_proba, tier2_proba, tier1_proba = 0.8, 0.6, 0.33
            tier3_pts, tier2_pts, tier1_pts = 1, 1, 1
            is_vip = False
            
            # Nếu là VIP Ensemble, nạp file allocation rules để lấy 3 mốc phân bổ vốn
            rules_file = f_path.replace('MB_xgb_vip_ensemble_', 'MB_allocation_rules_')
            if os.path.exists(rules_file):
                is_vip = True
                with open(rules_file, 'r', encoding='utf-8') as rf:
                    rules = json.load(rf)
                    tier3_proba = rules.get('tier3_proba', 0.8)
                    tier2_proba = rules.get('tier2_proba', 0.6)
                    tier1_proba = rules.get('min_proba', 0.33)
                    tier3_pts = rules.get('tier3_pts', 15)
                    tier2_pts = rules.get('tier2_pts', 6)
                    tier1_pts = rules.get('tier1_pts', 1)
            
            log_status(f'Running inference for {model_name}...')
            
            # Ghi chú luật chơi nếu là VIP
            if is_vip:
                html_content += f'<p><i>Quy tắc phân bổ vốn: Cấp S (>{tier3_proba:.1%}) = {tier3_pts}u | Cấp A (>{tier2_proba:.1%}) = {tier2_pts}u | Thăm dò (>{tier1_proba:.1%}) = {tier1_pts}u</i></p>'
            
            html_content += '<table><tr><th>Ngày</th><th>Tín Hiệu (Mã)</th><th>Độ Tự Tin (%)</th><th>Tỷ Trọng Vốn (Units)</th><th>Kết quả Phiên</th><th>PnL Phiên (VND)</th><th>PnL Lũy Kế (VND)</th></tr>'
            
            cumulative_pnl = 0
            
            for date_str in dates:
                day_data = df_target[df_target['date'] == date_str].copy()
                X_day = X_infer_all.loc[day_data.index]
                
                preds = model.predict(adapt_dmatrix(X_day, model))
                day_data['proba'] = preds
                
                if 'khung3' in mod_pattern:
                    hit_col = 'match_2_hits_next_3_days' if 'match_2_hits_next_3_days' in day_data.columns else 'match_2_hits'
                elif 'top_2' in mod_pattern:
                    hit_col = 'is_top_2'
                else:
                    hit_col = 'match_2_hits'
                    
                # Threshold là mốc thấp nhất để ra tín hiệu
                threshold = tier1_proba if is_vip else 0.33
                
                # Lọc ra các số đạt chuẩn
                bets = day_data[day_data['proba'] >= threshold]
                
                nums_str = []
                probs_str = []
                pts_str = []
                hits_str = []
                
                daily_pnl = 0
                is_unresolved = (date_str == '2026-06-11') # Ngày hôm nay chưa chốt phiên
                
                if bets.empty:
                    # Lấy số cao nhất để Quan Sát
                    bets = day_data.sort_values(by='proba', ascending=False).head(1)
                    for _, r in bets.iterrows():
                        num = int(r['number'])
                        prob = r['proba']
                        nums_str.append(f'{num:02d} (Đứng ngoài)')
                        probs_str.append(f'{prob:.1%}')
                        pts_str.append('0u')
                        hits_str.append('-')
                else:
                    # Nếu có số đạt chuẩn, lấy TẤT CẢ các số đạt chuẩn (hoặc max 3 số cao nhất)
                    bets = bets.sort_values(by='proba', ascending=False).head(3)
                    for _, r in bets.iterrows():
                        num = int(r['number'])
                        prob = r['proba']
                        hit = r.get(hit_col, 0)
                        
                        # Tính toán Phân bổ điểm
                        pts = 1
                        pts_label = "1u (Tiêu chuẩn)"
                        if is_vip:
                            if prob >= tier3_proba:
                                pts = tier3_pts
                                pts_label = f"<b>{pts}u (Cấp S 💎)</b>"
                            elif prob >= tier2_proba:
                                pts = tier2_pts
                                pts_label = f"<b>{pts}u (Cấp A ⭐)</b>"
                            else:
                                pts = tier1_pts
                                pts_label = f"{pts}u (Thăm dò)"
                                
                        nums_str.append(f'{num:02d}')
                        probs_str.append(f'{prob:.1%}')
                        pts_str.append(pts_label)
                        
                        if is_unresolved:
                            hits_str.append('<i>Chờ chốt phiên</i>')
                        elif hit > 0:
                            hits_str.append(f'<span class=\"win\">Khớp lệnh ({hit} TP)</span>')
                        else:
                            hits_str.append('<span class=\"loss\">Stop Loss</span>')
                            
                        # Tính toán PnL
                        if not is_unresolved:
                            if 'top_2' in mod_pattern: # Phái sinh
                                cost = pts * 1000
                                revenue = hit * pts * 70000
                            elif 'khung3' in mod_pattern: # Trung hạn (Mất 3 lần chi phí vốn)
                                cost = pts * 23000 * 3
                                revenue = hit * pts * 80000
                            else: # VIP Ensemble / Cơ sở
                                cost = pts * 23000
                                revenue = hit * pts * 80000
                            
                            daily_pnl += (revenue - cost)
                
                cumulative_pnl += daily_pnl
                
                pnl_color = "win" if daily_pnl > 0 else ("loss" if daily_pnl < 0 else "")
                daily_pnl_str = f'<span class="{pnl_color}">{daily_pnl:,} đ</span>' if not is_unresolved else '-'
                
                cum_pnl_color = "win" if cumulative_pnl > 0 else ("loss" if cumulative_pnl < 0 else "")
                cum_pnl_str = f'<span class="{cum_pnl_color}"><b>{cumulative_pnl:,} đ</b></span>' if not is_unresolved else '-'
                
                html_content += f'<tr><td>{date_str}</td><td>{"<br>".join(nums_str)}</td><td>{"<br>".join(probs_str)}</td><td>{"<br>".join(pts_str)}</td><td>{"<br>".join(hits_str)}</td><td>{daily_pnl_str}</td><td>{cum_pnl_str}</td></tr>'
                
            html_content += '</table>'
            
    html_content += '</body></html>'
    
    out_path = 'docs/reports/AI_Historical_Bets_MB.html'
    os.makedirs('docs/reports', exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f'Done! Đã xuất HTML ra {out_path}')

if __name__ == '__main__':
    try:
        generate_report()
    except Exception as e:
        import traceback
        with open('error.log', 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
