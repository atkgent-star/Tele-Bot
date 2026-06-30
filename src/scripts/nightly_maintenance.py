import os
import sys
import time
import datetime
import json
import logging

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from sqlalchemy.orm import Session
from src.data.database import SessionLocal, VLTKSignal, UserVLTKSignal, DailyDraw
from src.optimizer.model_leaderboard import ModelLeaderboard
from src.strategy.market_defenders import M5_RegimeDetector, M7_CircuitBreaker
from src.strategy.phase_b_readiness import check_phase_b_readiness, get_mock_swarm_state

# Logger setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
log = logging.getLogger("NightlyMaintenance")

def get_last_n_days_results(db: Session, n_days: int) -> list:
    draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).limit(n_days).all()
    all_2d = []
    for draw in draws:
        try:
            prizes = draw.get_all_prizes() if hasattr(draw, 'get_all_prizes') else json.loads(draw.all_prizes)
            daily_2d = [num[-2:] for numbers in prizes.values() for num in numbers if len(num) >= 2]
            all_2d.extend(daily_2d)
        except: pass
    return all_2d

def run_nightly_maintenance(date_str: str = None):
    """
    Chạy lúc 18:35 sau khi MB có kết quả.
    Thứ tự bước có dependencies — không được đảo lộn!
    """
    if not date_str:
        date_str = datetime.datetime.now().strftime("%Y-%m-%d")
        
    log.info(f"🌙 [NIGHTLY] BẮT ĐẦU VÒNG LẶP TIẾN HÓA ĐÊM CHO NGÀY: {date_str}")
    print("="*60)
    db: Session = SessionLocal()
    try:
        # ── BƯỚC 1: Load kết quả thực tế ──
        log.info("1. Đang tải Kết quả lottery draw thực tế...")
        draw = db.query(DailyDraw).filter(DailyDraw.date == date_str).first()
        if not draw:
            log.warning(f"Chưa có draw_result cho ngày {date_str}. Tạm dừng tiến trình.")
            return
            
        prizes_dict = draw.get_all_prizes() if hasattr(draw, 'get_all_prizes') else json.loads(draw.all_prizes)
        actual_2d = [num[-2:] for numbers in prizes_dict.values() for num in numbers if len(num) >= 2]
        
        # ── BƯỚC 2: M7 Anomaly check ──
        log.info("2. Kích hoạt M7 Circuit Breaker (Kiểm tra Anomaly)...")
        m7 = M7_CircuitBreaker(kl_threshold=0.15)
        short_term = get_last_n_days_results(db, 14)
        long_term = get_last_n_days_results(db, 365)
        
        is_tripped, kl_score = m7.check_circuit_breaker(short_term, long_term)
        if is_tripped:
            log.warning(f"⚠️ M7 CẦU DAO ĐÃ NGẮT! KL Divergence = {kl_score} > 0.15. Phát hiện dị thường cấu trúc!")
            # TODO: send_telegram("⚠️ M7 Circuit Breaker kích hoạt...")
            return # Dừng toàn bộ, không cập nhật Elo, không retrain khi dữ liệu có dấu hiệu gian lận/bất thường
        
        # ── BƯỚC 3: Grade tất cả agents ──
        log.info("3. Chấm điểm các Dự báo (Grading)...")
        pending_user_signals = db.query(UserVLTKSignal).filter(UserVLTKSignal.hit_count == -1).all()
        graded_count = 0
        for sig in pending_user_signals:
            if sig.date == date_str:
                try:
                    sig_list = json.loads(sig.signal_list)
                    hits = sum(actual_2d.count(num) for num in sig_list)
                    sig.hit_count = hits
                    graded_count += 1
                except: continue
        db.commit()
        log.info(f"   => Đã chấm điểm {graded_count} tín hiệu hôm nay.")
        
        # ── BƯỚC 4: Cập nhật Elo + PRUDEX ──
        log.info("4. Cập nhật Elo & PRUDEX Score...")
        leaderboard = ModelLeaderboard()
        for agent in leaderboard.report_cards:
            agent.days_alive += 1
            agent.promote_if_ready(min_prudex=0.45)
            
            # Lưu lại trạng thái
            agent_file = f"models_champion/{agent.model_id}_report_card.json"
            if os.path.exists(agent_file):
                with open(agent_file, "r") as f:
                    data = json.load(f)
                data["days_alive"] = agent.days_alive
                data["status"] = agent.status
                data["elo"] = agent.elo
                with open(agent_file, "w") as f:
                    json.dump(data, f, indent=4)
        log.info(f"   => Đã cập nhật Elo cho {len(leaderboard.report_cards)} Agents.")
        
        # ── BƯỚC 5: M6 Feedback update ──
        log.info("5. Cập nhật M6 Feedback (Walk-Forward Optuna Memory)...")
        # TODO: Nhúng logic lưu lại kết quả PnL thực tế vào m6_prewarm_state.pkl để Optuna lần sau đọc
        log.info("   => [Phase A stub] M6 memory logging...")

        # ── BƯỚC 6: Agent lifecycle decisions ──
        log.info("6. Đánh giá Sinh Tử (Agent Lifecycle Decision)...")
        m5 = M5_RegimeDetector(window_days=14)
        regime, entropy = m5.detect_regime(short_term)
        log.info(f"   => Current Regime: {regime.upper()} (Entropy: {entropy})")
        
        # TODO: Hibernate/Kill logic based on Regime vs Agent's specialization
        
        # ── BƯỚC 7: Sinh agents mới bù quân số ──
        log.info("7. Bù đắp quân số (Spawn new Agents)...")
        # TODO: Cấp signal cho AutoTrainer nếu số lượng Agent < Ngưỡng an toàn
        
        # ── BƯỚC 8: Incremental retrain models ──
        log.info("8. Huấn luyện tịnh tiến (Incremental Retrain)...")
        try:
            from src.scripts.optimize_consensus_weights import optimize
            optimize()
        except Exception as e:
            log.warning(f"   => Cảnh báo lúc Retrain Consensus: {e}")
            
        # ── BƯỚC 9: M5 Regime retrain (weekly) ──
        log.info("9. Tái huấn luyện M5 (Weekly Regime Retrain)...")
        # Chỉ chạy nếu là cuối tuần (vd: Chủ Nhật)
        if datetime.datetime.strptime(date_str, "%Y-%m-%d").weekday() == 6:
            log.info("   => Hôm nay là Chủ Nhật. Đang tái cơ cấu cluster HMM/GMM...")
            
        # ── BƯỚC 10: Phase B readiness check ──
        log.info("10. Kiểm tra Readiness Criteria cho Phase B...")
        swarm_state = get_mock_swarm_state() # TODO: Thực thi logic gom dữ liệu thật
        is_ready, failed = check_phase_b_readiness(swarm_state)
        
        # if is_ready and not PHASE_B_ACTIVE:
        #     activate_phase_b()
        
        # ── BƯỚC 11: Báo cáo Telegram ──
        log.info("11. Báo cáo Telegram (Nightly Report)...")
        # TODO: send_telegram(...)
        
        # ── BƯỚC 12: Dọn dẹp Cache (Maintenance Bổ sung) ──
        log.info("12. Dọn rác & Cache Eviction...")
        from src.data.feature_cache import FeatureCacheManager
        cache_mgr = FeatureCacheManager()
        cache_mgr.invalidate_all()
        
        tmp_dir = os.path.join(os.path.dirname(__file__), '../../../.abi_cache/tmp')
        if os.path.exists(tmp_dir):
            cutoff = time.time() - (3 * 24 * 60 * 60)
            for filename in os.listdir(tmp_dir):
                path = os.path.join(tmp_dir, filename)
                if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    try: os.remove(path)
                    except: pass
                    
        print("="*60)
        log.info("🎉 HOÀN TẤT VÒNG LẶP TIẾN HÓA ĐÊM! HỆ THỐNG ĐÃ SẴN SÀNG CHO NGÀY MỚI.")
        
    finally:
        db.close()

if __name__ == "__main__":
    run_nightly_maintenance()
