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
            
            numbers = [f"{n:02d}" for n, p in top_nums]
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
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=f"m3_{stream}",
                        predicted_numbers=json.dumps([{"stream": stream, "numbers": nums}]),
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
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=f"m3_{stream}",
                        predicted_numbers=json.dumps([{"stream": stream, "numbers": nums}]),
                        confidence_score=proba,
                        status="PENDING"
                    )
                    db.add(signal)
                    
        db.commit()
        print("✅ Đã lưu kết quả dự báo thành công!")
    except Exception as e:
        db.rollback()
        print(f"❌ Lỗi khi lưu dự báo vào DB: {e}")
    finally:
        db.close()
