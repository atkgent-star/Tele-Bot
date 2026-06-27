from datetime import datetime, timedelta
from src.data.database import SessionLocal, ModelSignal
from sqlalchemy import func

def run_kelly_allocation(proba_dict):
    """Tính toán Kelly Sizing và rủi ro Drawdown"""
    print("\n⚙️ Đang tính toán Kelly Sizing...")
    kelly_allocations = {}
    drawdown_warnings = {}
    try:
        from src.strategy.module1_allocator import Module1Allocator
        allocator = Module1Allocator()
        
        # Query PnL 30 ngày cho 6 stream -> dùng làm Drawdown Protection
        cutoff_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

        db = SessionLocal()
        stream_roi_query = db.query(
            ModelSignal.model_name,
            func.sum(ModelSignal.actual_pnl).label("total_pnl"),
            func.count(ModelSignal.id).label("cnt")
        ).filter(
            ModelSignal.date >= cutoff_date,
            ModelSignal.actual_pnl != None
        ).group_by(ModelSignal.model_name).all()

        COST_MAP = {"match2": 23000, "match3": 23000, "top2": 10000,
                    "top3": 10000, "combo2": 10000, "combo3": 10000}
        stream_performances = {}
        for row in stream_roi_query:
            for stream_key in COST_MAP:
                if stream_key in row.model_name:
                    total_cost = row.cnt * COST_MAP[stream_key]
                    stream_performances[stream_key] = row.total_pnl / total_cost if total_cost > 0 else 0.0

        db.close()
        print(f"[TASK8] stream_performances computed for {len(stream_performances)} streams")
        
        alloc_input = {}
        if "m1_match2" in proba_dict and proba_dict["m1_match2"]:
            alloc_input["match2"] = max(proba_dict["m1_match2"].values())
        if "m1_top2" in proba_dict and proba_dict["m1_top2"]:
            alloc_input["top2"] = max(proba_dict["m1_top2"].values())
            
        allocation_result = allocator.allocate(alloc_input, stream_performances)
        if allocation_result:
            kelly_allocations = allocation_result
            print(f"✅ Đã tính toán Kelly Sizing cho {len(kelly_allocations)} luồng: {kelly_allocations}")
    except Exception as e:
        import traceback
        print(f"⚠️ Lỗi Module1Allocator: {e}")
        traceback.print_exc()
        
    return kelly_allocations, drawdown_warnings
