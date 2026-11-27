from datetime import datetime
import json
import os
import sys
import tempfile

# Ensure src module can be imported
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from src.data.database import SessionLocal, DailyDraw
from src.strategy.b1_regime_radar import B1_RegimeRadar, build_features_from_history


def _write_regime_state_latest(
    regime_info: dict,
    latest_path: str = "cache/regime_state_latest.json",
) -> dict:
    """
    Atomically write cache/regime_state_latest.json with consecutive Chaos tracking.
    (Ghi nguyên tử cache/regime_state_latest.json kèm bộ đếm số ngày Chaos liên tiếp.)
    """
    parent_dir = os.path.dirname(latest_path) or "."
    os.makedirs(parent_dir, exist_ok=True)

    prev_data = {}
    if os.path.exists(latest_path):
        try:
            with open(latest_path, "r", encoding="utf-8") as f:
                prev_data = json.load(f) or {}
        except (OSError, json.JSONDecodeError, TypeError):
            prev_data = {}

    state_val = str(regime_info.get("state", "Unknown"))
    is_chaos = state_val.strip().upper() == "CHAOS"
    prev_state_val = str(
        prev_data.get("regime_state") or prev_data.get("state") or ""
    ).strip().upper()
    prev_chaos_days = int(prev_data.get("chaos_consecutive_days", 0) or 0)

    if is_chaos:
        if prev_state_val == "CHAOS":
            chaos_consecutive_days = (prev_chaos_days if prev_chaos_days > 0 else 1) + 1
        else:
            chaos_consecutive_days = 1
    else:
        chaos_consecutive_days = 0

    payload = {
        "regime_state": state_val,
        "state": state_val,
        "cluster": int(regime_info.get("cluster", 0) or 0),
        "n_states": int(regime_info.get("n_states", 0) or 0),
        "confidence": float(regime_info.get("confidence", 0.0) or 0.0),
        "description": regime_info.get("description", ""),
        "chaos_consecutive_days": chaos_consecutive_days,
        "updated_at": datetime.now().isoformat(),
    }

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=parent_dir,
            prefix="regime_state_latest_",
            suffix=".tmp",
            delete=False,
            encoding="utf-8",
        ) as tmp_file:
            tmp_path = tmp_file.name
            json.dump(payload, tmp_file, indent=4, ensure_ascii=False)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, latest_path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise

    return payload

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
        fallback_info = {
            "state": "Unknown",
            "cluster": 0,
            "n_states": 0,
            "confidence": 0,
            "description": "Not enough history data"
        }
        radar._save_to_cache(fallback_info)
        _write_regime_state_latest(fallback_info)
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
        _write_regime_state_latest(info)
        
        print("\n=== KẾT QUẢ HIỆN TẠI ===")
        print(f"Trạng thái: {regime}")
        print(f"Confidence: {info['confidence']*100:.1f}%")
        print("Đã lưu vào cache/system_state.json và cache/regime_state_latest.json")
    else:
        print("⚠️ Fit HMM thất bại!")

if __name__ == "__main__":
    main()
