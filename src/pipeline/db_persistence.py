import json
from src.data.database import SessionLocal, ModelSignal

def save_all_signals_to_db(proba_dict, m3_allocation, infer_date):
    """Lưu kết quả M1, M2, M3 vào DB"""
    print("\n💾 Đang lưu dữ liệu dự báo vào Database...")
    db = SessionLocal()
    try:
        db.query(ModelSignal).filter(
            ModelSignal.date == infer_date,
            ModelSignal.region == "MB",
            ModelSignal.status == "PENDING"
        ).delete()
        
        # Save M1, M2 models
        for model_name, probas in proba_dict.items():
            if not probas: continue
            top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:3]
            if not top_nums: continue
            
            if "top3" in model_name or "match3" in model_name:
                numbers = [str(n).zfill(3) for n, p in top_nums]
            else:
                numbers = [str(n).zfill(2) for n, p in top_nums]
            mean_proba = sum(p for n, p in top_nums) / len(top_nums)
            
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
        if m3_allocation and isinstance(m3_allocation, dict):
            for alloc in m3_allocation.get("allocations", []):
                stream = alloc.get("stream", "top_2")
                nums = alloc.get("numbers", [])
                proba = alloc.get("confidence", 0.0)
                if nums:
                    if "3" in stream:
                        formatted_nums = [str(n).zfill(3) for n in nums]
                    else:
                        formatted_nums = [str(n).zfill(2) for n in nums]
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=f"m3_{stream}",
                        predicted_numbers=json.dumps([{"stream": stream, "numbers": formatted_nums}]),
                        confidence_score=proba,
                        status="PENDING"
                    )
                    db.add(signal)
        elif m3_allocation and isinstance(m3_allocation, list):
            for alloc in m3_allocation:
                stream = alloc.get("stream", "top_2")
                nums = alloc.get("numbers", [])
                proba = alloc.get("confidence", 0.0)
                if nums:
                    if "3" in stream:
                        formatted_nums = [str(n).zfill(3) for n in nums]
                    else:
                        formatted_nums = [str(n).zfill(2) for n in nums]
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=f"m3_{stream}",
                        predicted_numbers=json.dumps([{"stream": stream, "numbers": formatted_nums}]),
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
