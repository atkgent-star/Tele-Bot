import os
import json
import logging
from typing import Optional
from src.data.database import SessionLocal, ModelSignal, DailyDraw, DailyDrawMT, DailyDrawMN

logger = logging.getLogger("GradingEngine")

from src.strategy.evolutionary_gym import get_payout_config

def load_payout_config(bookmaker: str = "offline"):
    """Tải bảng tham số Payout chuẩn từ get_payout_config"""
    return {
        "MB": get_payout_config("MB", bookmaker),
        "MT": get_payout_config("MT", bookmaker),
        "MN": get_payout_config("MN", bookmaker),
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
                is_match2  = any(k in model_name for k in ["match_2", "match2", "ensemble", "lo2", "khung3", "intraday", "m4_meta", "a_allocator"])
                # is_match3 : Match3 (3 chữ số cuối, tính số nháy)
                is_match3  = any(k in model_name for k in ["match_3", "match3"])
                # is_top2   : Top2 (2 chữ số cuối giải ĐB)
                is_top2    = any(k in model_name for k in ["top_2", "top2", "intraday_de"])
                # is_top3   : Top3 / 3-Digit (3 chữ số cuối giải ĐB)
                is_top3    = any(k in model_name for k in ["top_3", "top3", "3cang", "3_cang", "l3_cang"])
                # Combo và M8 giữ nguyên
                is_xien    = any(k in model_name for k in ["combo_2", "combo_3", "combo2", "combo3", "xien", "cb2_meta", "cb3_meta", "cb2", "cb3", "cb4"])
                is_m8_combo = "m8_consensus" in model_name
                # ─────────────────────────────────────────────────────────────────

                # Lấy kết quả thực tế với đúng số chữ số
                if is_match3:
                    actuals = get_actual_lo_results(db, date_str, region, digits=3)
                elif is_match2:
                    actuals = get_actual_lo_results(db, date_str, region, digits=2)
                elif is_xien or is_m8_combo:
                    # Combo và Combo bắt buộc đối soát với toàn bộ 27 giải Combo Tô
                    actuals = get_actual_lo_results(db, date_str, region, digits=2)
                elif is_top3:
                    actuals = get_actual_results(db, date_str, region, digits=3)
                else:
                    # Top2 mặc định → 2 chữ số giải Đặc Biệt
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
                    cost_per_num   = float(payouts.get("match3_cost", payouts.get("match2_cost", 115.0)))
                    reward_per_num = float(payouts.get("match3_payout", 2000.0))
                elif is_match2:
                    cost_per_num   = float(payouts.get("match2_cost", 115.0))
                    reward_per_num = float(payouts.get("match2_payout", 400.0))
                elif is_top3:
                    cost_per_num   = float(payouts.get("top3_cost", 10.0))
                    reward_per_num = float(payouts.get("top3_payout", 4000.0))
                elif is_xien or is_m8_combo:
                    cost_per_num   = float(payouts.get("combo2_cost", 50.0))
                    reward_per_num = float(payouts.get("combo2_payout", 500.0))
                    if (is_m8_combo or is_xien) and ("combo3" in model_name or "cb3" in model_name or "combo3" in model_name):
                        cost_per_num   = float(payouts.get("combo3_cost", 50.0))
                        reward_per_num = float(payouts.get("combo3_payout", 2000.0))
                else:  # Top2 mặc định
                    cost_per_num   = float(payouts.get("top2_cost", 10.0))
                    reward_per_num = float(payouts.get("top2_payout", 700.0))

                # Tính kết quả PnL theo loại stream
                if is_xien:
                    # Combo / Combo: Duyệt tổ hợp C(n, k), thắng khi toàn bộ số trong cặp/bộ đều nổ trong 27 giải
                    import itertools
                    k_combo = 3 if ("combo3" in model_name or "combo_3" in model_name or "cb3" in model_name) else 2
                    pairs = []
                    if any("-" in str(p) for p in preds):
                        for p in preds:
                            parts = [str(x).strip().zfill(2) for x in str(p).replace("[", "").replace("]", "").split("-") if str(x).strip()]
                            if len(parts) >= k_combo:
                                pairs.append(parts[:k_combo])
                    elif len(preds) >= k_combo:
                        clean_nums = [str(x).zfill(2) for x in preds]
                        pairs = [list(c) for c in itertools.combinations(clean_nums, k_combo)]

                    if pairs:
                        winning_combos = sum(1 for combo in pairs if all(num in actuals for num in combo))
                        total_cost = len(pairs) * cost_per_num
                        total_reward = winning_combos * reward_per_num
                        net_pnl = total_reward - total_cost
                        is_win = winning_combos > 0
                    else:
                        total_cost = 0.0
                        total_reward = 0.0
                        net_pnl = 0.0
                        is_win = False
                elif is_match2 or is_match3:
                    # Match: đếm số nháy thực tế
                    total_hits = sum(actuals.count(p) for p in preds)
                    total_cost   = len(preds) * cost_per_num
                    total_reward = total_hits * reward_per_num
                    net_pnl = total_reward - total_cost
                    # Lệnh được tính là WIN nếu PnL dương (hoặc ít nhất hòa vốn với 1 số đơn lẻ)
                    is_win  = (net_pnl > 0) if ("allocator" in model_name or len(preds) > 3) else (total_hits > 0)
                elif is_m8_combo:
                    # Combo: tất cả số trong combo phải về mới thắng
                    hits   = [p for p in preds if p in actuals]
                    is_win = len(hits) == len(preds) and len(preds) > 0
                    total_cost   = cost_per_num
                    total_reward = reward_per_num if is_win else 0.0
                    net_pnl      = total_reward - total_cost
                else:
                    # Top2, Top3: chỉ cần 1 số về là thắng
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

