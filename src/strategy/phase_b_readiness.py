# src/strategy/phase_b_readiness.py
import logging

log = logging.getLogger(__name__)

PHASE_B_READINESS_CRITERIA = {
    # Điều kiện dữ liệu
    'min_oof_days': 60,                    # Tối thiểu 60 ngày OOF predictions
    'min_active_agents_per_stream': 10,    # Mỗi stream phải có ≥ 10 agent active
    'min_streams_with_positive_pnl': 4,   # ≥ 4/6 streams đang có PnL dương
    
    # Điều kiện chất lượng agent
    'min_avg_elo_spread': 150,             # Elo phân hóa rõ (max-min ≥ 150)
    'min_top_agent_prudex': 0.50,         # Agent tốt nhất PRUDEX ≥ 0.50
    
    # Điều kiện ổn định
    'min_stable_days': 14,                 # 14 ngày liên tiếp không có mass die-off
    'max_daily_death_rate': 0.10,          # Không quá 10% agents chết mỗi ngày
}

def check_phase_b_readiness(swarm_state: dict) -> tuple:
    """
    Trả về (is_ready, failed_criteria).
    Tất cả criteria phải pass để kích hoạt Phase B.
    """
    failed = []
    
    for criterion, threshold in PHASE_B_READINESS_CRITERIA.items():
        actual = swarm_state.get(criterion, 0)
        if actual < threshold:
            failed.append(f"{criterion}: {actual:.2f} < {threshold}")
            
    is_ready = len(failed) == 0
    if not is_ready:
        log.info(f"⏳ Phase B chưa sẵn sàng. Các điều kiện chưa đạt: {failed}")
    else:
        log.info("🚀 TẤT CẢ ĐIỀU KIỆN ĐÃ ĐẠT! SẴN SÀNG KÍCH HOẠT PHASE B!")
        
    return is_ready, failed

def get_mock_swarm_state() -> dict:
    """Hàm giả lập lấy trạng thái hệ thống. Sẽ thay bằng logic thật quét thư mục models_champion/ và DB"""
    return {
        'min_oof_days': 0, # Mới Phase A ngày đầu
        'min_active_agents_per_stream': 0,
        'min_streams_with_positive_pnl': 0,
        'min_avg_elo_spread': 0,
        'min_top_agent_prudex': 0.0,
        'min_stable_days': 0,
        'max_daily_death_rate': 0.0,
    }
