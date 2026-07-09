import os
import sys
import json
import sqlite3
import pandas as pd
from datetime import datetime

# Fix unicode error in Windows console
sys.stdout.reconfigure(encoding='utf-8')
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.strategy.market_defenders import M5_RegimeDetector, M7_CircuitBreaker
from src.strategy.vltk.meta_learner import MetaLearner
from src.optimizer.model_leaderboard import ModelLeaderboard, get_regime_kelly_fraction
from src.data.stake_audit_log import StakeAuditLog

DB_PATH = "dinhso.db"

def extract_2d_numbers(df, days) -> list:
    """Rút trích toàn bộ 2 số cuối của N ngày gần nhất từ DataFrame."""
    nums_2d = []
    recent_df = df.tail(days).reset_index(drop=True)
    for i in range(len(recent_df)):
        try:
            prizes = json.loads(recent_df.loc[i, 'all_prizes'])
        except:
            prizes = eval(recent_df.loc[i, 'all_prizes']) if isinstance(recent_df.loc[i, 'all_prizes'], str) else recent_df.loc[i, 'all_prizes']
            
        for prize_list in prizes.values():
            for num_str in prize_list:
                if len(str(num_str)) >= 2:
                    nums_2d.append(str(num_str)[-2:])
                else:
                    nums_2d.append(f"{int(num_str):02d}")
    return nums_2d

def run_live_trading():
    print("="*80)
    print("🚀 [DinhSo Live-Trading Orchestrator v2.1] KHỞI ĐỘNG HỆ THỐNG")
    print("="*80)
    
    # 1. TẢI DỮ LIỆU LỊCH SỬ
    if not os.path.exists(DB_PATH):
        print("❌ Lỗi: Không tìm thấy dinhso.db. Không thể phân tích thị trường.")
        return
        
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql("SELECT date, all_prizes, special_prize FROM daily_draws ORDER BY date ASC", conn)
    conn.close()
    
    if len(df) < 365:
        print("⚠️ Cảnh báo: Dữ liệu lịch sử chưa đủ 365 ngày. Cầu dao M7 có thể nhạy cảm hơn bình thường.")
    
    today_date = datetime.now()
    prev_special = str(df.iloc[-1]['special_prize'])
    last_date = df.iloc[-1]['date']
    
    print(f"📊 Đã tải dữ liệu thành công. Kết quả gần nhất: {last_date} (ĐB: {prev_special})")
    
    short_term_nums = extract_2d_numbers(df, days=14)
    long_term_nums = extract_2d_numbers(df, days=365)
    
    # 2. M5 & M7: MARKET DEFENDERS (PHÒNG THỦ)
    m5 = M5_RegimeDetector(window_days=14)
    regime, entropy = m5.detect_regime(short_term_nums)
    
    print(f"\n🛡️ [M5] Regime Detector: Entropy = {entropy}")
    print(f"   => Trạng thái thị trường: {regime.upper()}")
    
    m7 = M7_CircuitBreaker(kl_threshold=0.15)
    is_tripped, kl_div = m7.check_circuit_breaker(short_term_nums, long_term_nums)
    
    print(f"🛡️ [M7] Circuit Breaker: KL Divergence = {kl_div}")
    if is_tripped:
        print("   🚨 BÁO ĐỘNG ĐỎ: CẦU DAO TỔNG ĐÃ TỰ ĐỘNG NGẮT!")
        print("   => Phát hiện sự cố Thiên Nga Đen hoặc Lồng cầu bị thay đổi.")
        print("   => HỆ THỐNG ĐÃ CHẶN TOÀN BỘ CÁC LỆNH GIAO DỊCH VÀO HÔM NAY.")
        return # DỪNG NGAY LẬP TỨC
    else:
        print("   ✅ Cầu dao an toàn. Hệ thống vận hành bình thường.")
        
    # 3. A: THE ALLOCATOR (CHỐT SỐ & PHÂN BỔ)
    print("\n🧠 [A] Kích hoạt Allocator (Hội đồng chốt số)...")
    m4 = MetaLearner()
    
    # Ở phiên bản hiện tại, Allocator lấy tín hiệu từ các Engine Huyền Học (M2). M1 và M3 sẽ được plug-in thêm từ XGBoost.
    predictions = m4.predict_today(prev_special, today_date, regime=regime)
    
    if not predictions:
        print("❌ Lỗi: MetaLearner chưa được train. Xin hãy chạy MetaLearner().train() trước.")
        return
        
    # Lấy thông tin vốn (Mô phỏng vốn mặc định 10 triệu)
    BANKROLL = 10_000_000
    print(f"💰 Vốn khả dụng: {BANKROLL:,} VND")
    
    # 4. KELLY SIZING & STAKE AUDIT LOGGING
    audit_logger = StakeAuditLog()
    
    print("\n📝 [LỆNH GIAO DỊCH HÔM NAY]")
    for pred in predictions:
        # Giả định các agent này thuộc diện "Active". (Sau này đọc từ ModelLeaderboard)
        agent_status = "active" 
        kelly_fraction = get_regime_kelly_fraction(regime, agent_status)
        
        confidence = pred.get('confidence', 0)
        
        # Chỉ Allocate nếu tỷ lệ tự tin thực sự cao (vd > 40%) sau khi đã scale
        if confidence > 40.0:
            bet_amount = BANKROLL * kelly_fraction
            
            print(f"   ► [{pred['engine']}-{pred['variant']}] Khuyên Allocate: {pred['signals']}")
            print(f"      - Độ tự tin (Scaled): {confidence}%")
            print(f"      - Capital Allocation: {kelly_fraction*100}% ({bet_amount:,.0f} VND)")
            
            # Ghi Log Bất Biến
            audit_logger.log_decision(
                date_str=today_date.strftime("%Y-%m-%d"),
                regime=regime,
                signals=pred['signals'],
                base_confidence=pred.get('confidence', 0) / pred.get('multiplier_applied', 1.0), # Gỡ ngược ra base
                multiplier_applied=pred.get('multiplier_applied', 1.0),
                final_confidence=confidence,
                kelly_fraction=kelly_fraction,
                bet_amount=bet_amount,
                top_agents_voted=[f"{pred['engine']}-{pred['variant']}"]
            )
            
    print("\n✅ Quá trình Live-Trading hoàn tất. Chờ kết quả lúc 18:30!")

if __name__ == "__main__":
    run_live_trading()
