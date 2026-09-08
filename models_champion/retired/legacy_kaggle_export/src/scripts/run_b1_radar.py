import os
import sys

# Ensure src module can be imported
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from src.data.database import SessionLocal, DailyDraw
from src.strategy.b1_regime_radar import B1_RegimeRadar, build_features_from_history
import json

def get_recent_results_from_db(days=90):
    """
    Fetch historical daily results from DB to build HMM features.
    We need actual winning numbers per day.
    """
    db = SessionLocal()
    try:
        draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).limit(days).all()
        draws.reverse() # Tăng dần theo thời gian
        
        history = []
        for d in draws:
            try:
                prizes = json.loads(d.all_prizes) if d.all_prizes else {}
                nums = []
                for k, v_list in prizes.items():
                    for n in v_list:
                        s_num = str(n)
                        if len(s_num) >= 2:
                            nums.append(s_num[-2:])
                        else:
                            nums.append(s_num.zfill(2))
                if nums:
                    history.append(nums)
            except (KeyError, ValueError, TypeError, json.JSONDecodeError):
                pass
        return history
    finally:
        db.close()

def main():
    print("🚀 B1 Regime Radar (HMM) - Initializing...")
    try:
        import hmmlearn
    except ImportError:
        print("⚠️ LỖI: Chưa cài đặt hmmlearn. Chạy: pip install hmmlearn")
        return
        
    history = get_recent_results_from_db(days=365)
    
    if len(history) < 14:
        print(f"⚠️ Không đủ lịch sử ({len(history)} days). Cần ít nhất 14 ngày.")
        # Fallback dummy for UI
        radar = B1_RegimeRadar()
        radar._save_to_cache({
            "state": "Unknown",
            "cluster": 0,
            "n_states": 0,
            "confidence": 0,
            "description": "Not enough history data"
        })
        return
        
    print(f"✅ Đã tải {len(history)} ngày lịch sử từ Database.")
    
    # Build features
    features_df = build_features_from_history(history)
    print("✅ Đã xây dựng Feature (Entropy, Volatility).")
    
    radar = B1_RegimeRadar()
    print("🔍 Đang fit mô hình HMM và tối ưu bằng BIC...")
    
    success = radar.fit_and_select(features_df, max_states=4)
    if success:
        print(f"✅ HMM model fit thành công! Số state tối ưu (BIC): {radar.n_states}")
        
        # Lấy feature của 1 ngày gần nhất
        recent_feature = features_df.values[-1]
        regime, info = radar.detect_regime(recent_feature)
        
        print("\n=== KẾT QUẢ HIỆN TẠI ===")
        print(f"Trạng thái: {regime}")
        print(f"Confidence: {info['confidence']*100:.1f}%")
        print("Đã lưu vào cache/system_state.json")
    else:
        print("⚠️ Fit HMM thất bại!")

if __name__ == "__main__":
    main()
