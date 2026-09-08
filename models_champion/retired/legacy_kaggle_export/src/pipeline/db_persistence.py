import json
from src.data.database import SessionLocal, ModelSignal

def save_all_signals_to_db(proba_dict, m3_allocation, infer_date):
    """Lưu kết quả M1, M2, M3 vào DB"""
    print("\n💾 Đang lưu dữ liệu dự báo vào Database...")
    db = SessionLocal()
    try:
        # Save M1, M2 models
        for model_name, probas in proba_dict.items():
            if not probas: continue
            import glob, os, numpy as np
            
            # Đọc threshold_pct của model từ file _threshold.json
            thr_pct = 97 # Default fallback
            files = glob.glob(f"models_champion/*{model_name}*_threshold.json")
            if files:
                try:
                    with open(files[0], "r") as f:
                        th_data = json.load(f)
                        thr_pct = th_data.get("threshold_pct", th_data.get("thr_pct", 97))
                except Exception:
                    pass
                    
            # Chọn các số vượt qua ngưỡng percentiles
            probas_vals = list(probas.values())
            if not probas_vals: continue
            
            threshold_val = float(np.percentile(probas_vals, thr_pct))
            
            # Nếu tất cả các số đều 0 hoặc threshold_val <= 0, ta lấy top 1 hoặc fallback
            if threshold_val <= 0:
                top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:1]
            else:
                top_nums = [(n, p) for n, p in probas.items() if p >= threshold_val]
                
            if not top_nums: continue
            
            # Sort lại theo proba giảm dần
            top_nums = sorted(top_nums, key=lambda x: x[1], reverse=True)

            if "top3" in model_name or "match3" in model_name:
                numbers = [str(n).zfill(3) for n, p in top_nums]
            else:
                numbers = [str(n).zfill(2) for n, p in top_nums]
            mean_proba = sum(p for n, p in top_nums) / len(top_nums)
            
            existing = db.query(ModelSignal).filter_by(
                date=infer_date, region="MB", model_name=model_name
            ).first()
            
            if existing:
                existing.predicted_numbers = json.dumps(numbers)
                existing.confidence_score = mean_proba
                existing.status = "PENDING"
            else:
                signal = ModelSignal(
                    date=infer_date,
                    region="MB",
                    model_name=model_name,
                    predicted_numbers=json.dumps(numbers),
                    confidence_score=mean_proba,
                    status="PENDING"
                )
                db.add(signal)
            
        # Save M3
        if m3_allocation:
            m3_list = m3_allocation.get("allocations", []) if isinstance(m3_allocation, dict) else m3_allocation
            for alloc in m3_list:
                stream = alloc.get("stream", "top_2")
                nums = alloc.get("numbers", [])
                proba = alloc.get("confidence", 0.0)
                if nums:
                    if "3" in stream:
                        formatted_nums = [str(n).zfill(3) for n in nums]
                    else:
                        formatted_nums = [str(n).zfill(2) for n in nums]
                        
                    model_name = f"m3_{stream}"
                    pred_json = json.dumps([{"stream": stream, "numbers": formatted_nums}])
                    
                    existing = db.query(ModelSignal).filter_by(
                        date=infer_date, region="MB", model_name=model_name
                    ).first()
                    
                    if existing:
                        existing.predicted_numbers = pred_json
                        existing.confidence_score = proba
                        existing.status = "PENDING"
                    else:
                        signal = ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name=model_name,
                            predicted_numbers=pred_json,
                            confidence_score=proba,
                            status="PENDING"
                        )
                        db.add(signal)
                    
        # Retry logic for DB commit
        max_retries = 3
        for attempt in range(max_retries):
            try:
                db.commit()
                print("✅ Đã lưu kết quả dự báo thành công!")
                break
            except Exception as e:
                db.rollback()
                if attempt < max_retries - 1:
                    print(f"⚠️ Lỗi commit DB (Attempt {attempt+1}/{max_retries}), retrying: {e}")
                    import time
                    time.sleep(1)
                else:
                    print(f"❌ Lỗi khi lưu dự báo vào DB sau {max_retries} lần thử: {e}")
    finally:
        db.close()
