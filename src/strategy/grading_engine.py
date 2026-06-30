import os
import json
import logging
from typing import Optional
from src.data.database import SessionLocal, ModelSignal, DailyDraw, DailyDrawMT, DailyDrawMN

logger = logging.getLogger("GradingEngine")

def load_payout_config():
    config_path = "payout_config.json"
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    # Default fallback
    return {
        "MB": {
            "top2_cost": 1.0, "top2_payout": 67.0,
            "match2_cost": 27.0, "match2_payout": 80.0,
            "top3_cost": 1.0, "top3_payout": 400.0,
            "combo2_cost": 1.0, "combo2_payout": 15.0
        }
    }

def get_actual_results(db, date_str, region, digits=2):
    """Lấy số Top (cuối giải ĐB) của một miền trong một ngày"""
    try:
        if region == "MB":
            draw = db.query(DailyDraw).filter(DailyDraw.date == date_str).first()
            if draw and draw.special_prize:
                return [draw.special_prize[-digits:]]
        elif region == "MT":
            draw = db.query(DailyDrawMT).filter(DailyDrawMT.date == date_str).all()
            results = []
            for d in draw:
                if d.special_prize:
                    results.append(d.special_prize[-digits:])
            return results
        elif region == "MN":
            draw = db.query(DailyDrawMN).filter(DailyDrawMN.date == date_str).all()
            results = []
            for d in draw:
                if d.special_prize:
                    results.append(d.special_prize[-digits:])
            return results
    except Exception as e:
        logger.error(f"Lỗi khi đọc draw_result Top 2 {region} ngày {date_str}: {e}")
    return []

def get_actual_lo_results(db, date_str, region, digits=2):
    """Lấy toàn bộ các số Match (số cuối của tất cả các giải) trong ngày để tính số nháy"""
    try:
        if region == "MB":
            draw = db.query(DailyDraw).filter(DailyDraw.date == date_str).first()
            if draw and draw.all_prizes:
                try:
                    prizes = json.loads(draw.all_prizes)
                    results = []
                    for key, num_list in prizes.items():
                        if isinstance(num_list, list):
                            for p in num_list:
                                if p and len(p) >= digits:
                                    results.append(p[-digits:])
                    return results
                except Exception as e:
                    logger.error(f"Lỗi parse all_prizes MB: {e}")
        elif region == "MT":
            draws = db.query(DailyDrawMT).filter(DailyDrawMT.date == date_str).all()
            results = []
            for d in draws:
                if d.all_prizes:
                    try:
                        prizes = json.loads(d.all_prizes)
                        if isinstance(prizes, dict):
                            for key, num_list in prizes.items():
                                if isinstance(num_list, list):
                                    for p in num_list:
                                        if p and len(p) >= digits:
                                            results.append(p[-digits:])
                        elif isinstance(prizes, list):
                            for p in prizes:
                                if isinstance(p, str) and len(p) >= digits:
                                    results.append(p[-digits:])
                    except Exception as e:
                        logger.error(f"Lỗi parse all_prizes MT: {e}")
            return results
        elif region == "MN":
            draws = db.query(DailyDrawMN).filter(DailyDrawMN.date == date_str).all()
            results = []
            for d in draws:
                if d.all_prizes:
                    try:
                        prizes = json.loads(d.all_prizes)
                        if isinstance(prizes, dict):
                            for key, num_list in prizes.items():
                                if isinstance(num_list, list):
                                    for p in num_list:
                                        if p and len(p) >= digits:
                                            results.append(p[-digits:])
                        elif isinstance(prizes, list):
                            for p in prizes:
                                if isinstance(p, str) and len(p) >= digits:
                                    results.append(p[-digits:])
                    except Exception as e:
                        logger.error(f"Lỗi parse all_prizes MN: {e}")
            return results
    except Exception as e:
        logger.error(f"Lỗi khi đọc draw_result Bao Match {region} ngày {date_str}: {e}")
    return []

def evaluate_daily_predictions(target_date: Optional[str] = None):
    """Chấm điểm thực tế các dự báo PENDING trong ngày hoặc tự động phát hiện tất cả các ngày PENDING"""
    db = SessionLocal()
    payout_config = load_payout_config()
    graded_count = 0

    try:
        if target_date is not None:
            dates_to_grade = [target_date]
        else:
            # Query tất cả các ngày duy nhất có trạng thái PENDING
            pending_dates = db.query(ModelSignal.date).filter(
                ModelSignal.status == "PENDING"
            ).distinct().all()
            dates_to_grade = [d[0] for d in pending_dates if d[0]]

        if not dates_to_grade:
            logger.info("ℹ️ Không tìm thấy ngày nào có tín hiệu PENDING để chấm điểm.")
            return 0

        logger.info(f"🔍 Bắt đầu chấm điểm cho các ngày: {dates_to_grade}")

        for date_str in dates_to_grade:
            signals = db.query(ModelSignal).filter(
                ModelSignal.date == date_str,
                ModelSignal.status == "PENDING"
            ).all()

            date_graded = 0
            for signal in signals:
                region = signal.region or "MB"
                model_name = signal.model_name.lower()
                
                # ── Phân loại stream theo 4 flag độc lập ──────────────────────────
                # is_match2 : Match2 (2 chữ số cuối, tính số nháy)
                is_match2  = any(k in model_name for k in ["match_2", "match2", "ensemble", "lo2", "khung3", "intraday", "m4_meta"])
                # is_match3 : Match3 (3 chữ số cuối, tính số nháy)
                is_match3  = any(k in model_name for k in ["match_3", "match3"])
                # is_top2   : Top2 (2 chữ số cuối giải ĐB)
                is_top2    = any(k in model_name for k in ["top_2", "top2", "intraday_de"])
                # is_top3   : Top3 / 3-Digit (3 chữ số cuối giải ĐB)
                is_top3    = any(k in model_name for k in ["top_3", "top3", "3cang", "3_cang", "l3_cang"])
                # Combo và M8 giữ nguyên
                is_xien    = any(k in model_name for k in ["combo_2", "combo_3", "combo2", "combo3", "xien"])
                is_m8_combo = "m8_consensus" in model_name
                # ─────────────────────────────────────────────────────────────────

                # Lấy kết quả thực tế với đúng số chữ số
                if is_match3:
                    actuals = get_actual_lo_results(db, date_str, region, digits=3)
                elif is_match2:
                    actuals = get_actual_lo_results(db, date_str, region, digits=2)
                elif is_top3:
                    actuals = get_actual_results(db, date_str, region, digits=3)
                else:
                    # Top2, Combo, M8 → 2 chữ số
                    actuals = get_actual_results(db, date_str, region, digits=2)

                if not actuals:
                    continue  # Chưa có draw_result thực tế

                try:
                    raw = json.loads(signal.predicted_numbers)
                    if isinstance(raw, list) and len(raw) > 0 and isinstance(raw[0], dict):
                        preds = []
                        for alloc in raw:
                            nums = alloc.get("numbers", [])
                            preds.extend([str(n) for n in nums])
                    else:
                        preds = [str(x) for x in raw] if isinstance(raw, list) else [str(raw)]
                except Exception:
                    preds = [str(signal.predicted_numbers)]

                # Ánh xạ cấu hình cost & payout tùy theo stream
                payouts = payout_config.get(region, payout_config["MB"])

                if is_match3:
                    # Match3 dùng payout của match2 vì cùng kiểu đặt nháy
                    cost_per_num   = payouts.get("match2_cost", 27.0)
                    reward_per_num = payouts.get("match2_payout", 80.0)
                elif is_match2:
                    cost_per_num   = payouts.get("match2_cost", 27.0)
                    reward_per_num = payouts.get("match2_payout", 80.0)
                elif is_top3:
                    cost_per_num   = payouts.get("top3_cost", 1.0)
                    reward_per_num = payouts.get("top3_payout", 400.0)
                elif is_xien or is_m8_combo:
                    cost_per_num   = payouts.get("combo2_cost", 1.0)
                    reward_per_num = payouts.get("combo2_payout", 15.0)
                    if is_m8_combo and isinstance(raw, list) and len(raw) > 0 and isinstance(raw[0], dict):
                        stream = raw[0].get("stream", "combo_2")
                        if stream == "combo_3":
                            reward_per_num = payouts.get("combo3_payout", 74.0)
                        elif stream == "combo_4":
                            reward_per_num = 250.0  # fallback
                else:  # Top2 mặc định
                    cost_per_num   = payouts.get("top2_cost", 1.0)
                    reward_per_num = payouts.get("top2_payout", 67.0)

                # Tính kết quả PnL theo loại stream
                if is_match2 or is_match3:
                    # Match: đếm số nháy thực tế
                    total_hits = sum(actuals.count(p) for p in preds)
                    total_cost   = len(preds) * cost_per_num
                    total_reward = total_hits * reward_per_num
                    net_pnl = total_reward - total_cost
                    is_win  = total_hits > 0
                elif is_m8_combo:
                    # Combo: tất cả số trong combo phải về mới thắng
                    hits   = [p for p in preds if p in actuals]
                    is_win = len(hits) == len(preds) and len(preds) > 0
                    total_cost   = cost_per_num
                    total_reward = reward_per_num if is_win else 0.0
                    net_pnl      = total_reward - total_cost
                else:
                    # Top2, Top3, Xien: chỉ cần 1 số về là thắng
                    hits = [p for p in preds if p in actuals]
                    total_cost   = len(preds) * cost_per_num
                    total_reward = len(hits) * reward_per_num
                    net_pnl  = total_reward - total_cost
                    is_win   = len(hits) > 0

                signal.actual_pnl = net_pnl
                signal.status = "WIN" if is_win else "LOSE"
                graded_count += 1
                date_graded += 1
            
            if date_graded > 0:
                logger.info(f"✅ Đã chấm điểm thực tế {date_graded} tín hiệu ngày {date_str}.")
            
        db.commit()
        return graded_count
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Lỗi chấm điểm thực tế: {e}")
        return 0
    finally:
        db.close()

if __name__ == "__main__":
    evaluate_daily_predictions()

