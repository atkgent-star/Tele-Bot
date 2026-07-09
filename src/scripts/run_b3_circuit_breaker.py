import os
import sys

# Ensure src module can be imported
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from src.data.database import SessionLocal, DailyDraw
from src.strategy.b3_circuit_breaker import B3_CircuitBreaker
import json
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("Run-B3-CircuitBreaker")

def get_numbers_history(days=365):
    """
    Fetch historical daily results from DB and flatten into a list of 2D numbers.
    """
    db = SessionLocal()
    try:
        draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).limit(days).all()
        # Không cần reverse, vì order từ mới nhất đến cũ nhất giúp ta lấy 14 ngày gần nhất dễ dàng.
        
        history_by_day = []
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
                    history_by_day.append(nums)
            except (KeyError, ValueError, TypeError, json.JSONDecodeError):
                pass
        return history_by_day
    finally:
        db.close()

def main():
    logger.info("🚀 B3 Circuit Breaker - Initializing...")
    
    # We fetch up to 365 days
    history_by_day = get_numbers_history(days=365)
    
    if len(history_by_day) < 30:
        logger.warning(f"⚠️ Không đủ dữ liệu lịch sử ({len(history_by_day)} ngày). Cần ít nhất 30 ngày để B3 hoạt động chính xác.")
        logger.warning("⚠️ B3: Bỏ qua kiểm tra, cho phép Pipeline tiếp tục (BYPASS MODE — chưa đủ data).")
        sys.exit(0)  # exit 0 = B3 không chặn, Pipeline được phép chạy tiếp
        
    # short-term = 14 ngày gần nhất (những phần tử đầu tiên vì list đang desc theo date)
    short_term_nested = history_by_day[:14]
    long_term_nested = history_by_day
    
    # Flatten
    short_term_nums = [n for day_list in short_term_nested for n in day_list]
    long_term_nums = [n for day_list in long_term_nested for n in day_list]
    
    logger.info(f"✅ Đã tải {len(short_term_nums)} số ngắn hạn (14 ngày) và {len(long_term_nums)} số dài hạn.")
    
    breaker = B3_CircuitBreaker()
    should_halt = breaker.check_and_update_breaker_state(short_term_nums, long_term_nums)
    
    logger.info(f"=== B3 STATUS: {breaker.state['status']} ===")
    logger.info(f"Tripped Days: {breaker.state['tripped_days']}")
    logger.info(f"Normal Streak: {breaker.state['consecutive_normal_days']}")
    logger.info(f"Shadow Mode: {breaker.state['is_shadow_mode']}")
    
    if should_halt:
        logger.error("🛑 B3 CẦU DAO ĐÃ KÍCH HOẠT LỆNH HARD-STOP!")
        sys.exit(3)  # Special exit code for B3 trip
    else:
        logger.info("✅ B3: Hệ thống an toàn để tiếp tục.")

if __name__ == "__main__":
    main()
