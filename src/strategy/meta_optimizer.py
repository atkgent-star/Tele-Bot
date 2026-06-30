import pandas as pd
import numpy as np
import logging
import json
import os

logger = logging.getLogger(__name__)

class MetaOptimizer:
    """
    Tầng 4: Meta-Optimizer (Quản trị vốn danh mục - Portfolio Risk Management).
    Sử dụng Tiêu chuẩn Kelly (Kelly Criterion) kết hợp Chiến thuật Phân Bổ Vốn Động (Dynamic Allocation):
    1. Base Kelly Criterion
    2. Drawdown Protection (Bảo vệ sụt giảm vốn)
    3. Momentum Multiplier (Hệ số phong độ)
    """
    
    def __init__(self, max_fraction: float = 0.05):
        """
        Khởi tạo Meta Optimizer.
        :param max_fraction: Tỷ lệ phân bổ tối đa cho một tín hiệu (Half-Kelly) để tránh cháy tài khoản. 
                             Mặc định 5% bankroll.
        """
        self.max_fraction = max_fraction
        
        # Load bảng tỷ lệ position (Odds) từ file config
        config_path = os.path.join(os.path.dirname(__file__), "config", "odds.json")
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                self.odds_table = json.load(f)
        except Exception as e:
            logger.warning(f"Không tìm thấy {config_path}, sử dụng Odds mặc định. Lỗi: {e}")
            self.odds_table = {
                "top_2": 98.0,
                "match_2": 3.478,
                "3cang": 959.0,
                "combo2": 16.0,
                "combo3": 73.0,
                "news": 2.478
            }
        
    def calculate_kelly(self, win_rate: float, odds: float) -> float:
        """
        Tính toán Tỷ lệ Kelly.
        f* = p - (q / b)
        :param win_rate: Xác suất thắng (p)
        :param odds: Tỷ lệ ăn (b)
        :return: Tỷ lệ phần trăm vốn nên position.
        """
        p = win_rate
        q = 1.0 - p
        
        if p == 0 or odds == 0:
            return 0.0
            
        f_star = p - (q / odds)
        
        # Nếu f* <= 0, tức là lợi thế thuộc về Nhà cái, KHÔNG Allocate (return 0)
        if f_star <= 0:
            return 0.0
            
        # Sử dụng Half-Kelly hoặc Max-Cap để an toàn
        return min(f_star * 0.5, self.max_fraction)
        
    def get_dynamic_kelly_fraction(self, base_kelly: float, streak: int, current_drawdown: float) -> float:
        """
        Chiến thuật Phân Bổ Vốn Động (Dynamic Allocation):
        Điều chỉnh tỷ trọng Kelly gốc dựa trên rủi ro hiện tại và phong độ.
        """
        # 1. Drawdown Protection (Phòng thủ khi lỗ)
        # Giảm vị thế khi tài khoản sụt giảm so với đỉnh (Peak Bankroll)
        dd_scalar = 1.0
        if current_drawdown >= 0.40:
            dd_scalar = 0.25  # Drawdown > 40%: Chuyển sang Quarter-Kelly (Phòng thủ cực đoan)
        elif current_drawdown >= 0.20:
            dd_scalar = 0.5   # Drawdown > 20%: Chuyển sang Half-Kelly

        # 2. Momentum Multiplier (Nhồi lệnh theo phong độ - Anti-Martingale)
        momentum_scalar = 1.0
        if streak >= 3:
            momentum_scalar = 1.5   # Chuỗi thắng >= 3: Nhồi thêm 50% vị thế
        elif streak == 2:
            momentum_scalar = 1.2   # Chuỗi thắng = 2: Tăng nhẹ 20%
        elif streak <= -3:
            momentum_scalar = 0.5   # Chuỗi thua >= 3: Cắt giảm 50% vị thế để bảo toàn vốn
            
        final_f = base_kelly * dd_scalar * momentum_scalar
        
        # Đảm bảo không vượt Max Cap trần (cho phép nhồi tối đa 1.5 lần max_fraction)
        return min(final_f, self.max_fraction * 1.5)

    def allocate_portfolio(self, signals: list, bankroll: float, stream_streaks: dict = None, current_drawdown: float = 0.0) -> dict:
        """
        Nhận vào danh sách các tín hiệu từ SignalDB (các luồng) và phân bổ vốn.
        :param signals: List of dicts, VD: [{"model_name": "de", "confidence": 0.02, "numbers": ["45"]}]
        :param bankroll: Tổng vốn hiện tại.
        :param stream_streaks: Dict chứa chuỗi thắng/thua của từng luồng.
        :param current_drawdown: Tỷ lệ sụt giảm tài khoản hiện tại từ đỉnh (VD: 0.15 = 15%).
        """
        allocations = []
        total_fraction = 0.0
        stream_streaks = stream_streaks or {}
        
        # Double/Repeat Protection: Lấy kết quả Top 2 và Match của 2 ngày gần nhất
        recent_des = []
        recent_los = []
        try:
            from src.data.database import SessionLocal, DailyDraw
            db = SessionLocal()
            draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).limit(2).all()
            for draw in draws:
                if draw.special_prize and len(draw.special_prize) >= 2:
                    recent_des.append(draw.special_prize[-2:])
                prizes = draw.get_all_prizes()
                day_los = []
                for prize_list in prizes.values():
                    for p in prize_list:
                        if len(p) >= 2:
                            day_los.append(p[-2:])
                recent_los.append(day_los)
            db.close()
        except Exception as e:
            logger.warning(f"Không thể đọc kết quả gần đây từ DB: {e}")

        for sig in signals:
            stream = sig.get("model_name", "lo")
            confidence = sig.get("confidence", 0.0) # Được hiểu là win_rate (p)
            
            odds = self.odds_table.get(stream, 0.0)
            
            # Tính Kelly Fraction gốc (Half-Kelly mặc định)
            base_kelly_f = self.calculate_kelly(win_rate=confidence, odds=odds)
            
            # Lấy chuỗi phong độ của luồng
            streak = stream_streaks.get(stream, 0)
            
            # Áp dụng Chiến thuật Phân Bổ Vốn Động
            final_f = self.get_dynamic_kelly_fraction(
                base_kelly=base_kelly_f, 
                streak=streak, 
                current_drawdown=current_drawdown
            )
            
            # Áp dụng Double/Repeat Protection để tránh position lại số vừa ra
            repeat_multiplier = 1.0
            for num in sig.get("numbers", []):
                # Chuẩn hóa về string 2 chữ số
                num_str = str(num).zfill(2)
                
                # Với luồng Top 2 (top_2)
                if stream == "top_2":
                    if len(recent_des) > 0 and num_str == recent_des[0]:
                        # Vừa về Top 2 hôm qua -> giảm 95% vị thế (gần như veto hoàn toàn)
                        repeat_multiplier = min(repeat_multiplier, 0.05)
                        logger.info(f"⚠️ VETO/HẠ VỊ THẾ: Số {num_str} vừa về Top 2 hôm qua. Giảm Kelly 95%.")
                    elif len(recent_des) > 1 and num_str == recent_des[1]:
                        # Vừa về Top 2 hôm kia -> giảm 50% vị thế
                        repeat_multiplier = min(repeat_multiplier, 0.5)
                        logger.info(f"⚠️ VETO/HẠ VỊ THẾ: Số {num_str} vừa về Top 2 hôm kia. Giảm Kelly 50%.")
                
                # Với luồng Match (match_2)
                elif stream == "match_2":
                    if len(recent_los) > 0 and num_str in recent_los[0]:
                        # Vừa về Match hôm qua -> giảm 20% vị thế (Match cold ngày 1)
                        repeat_multiplier = min(repeat_multiplier, 0.8)
                        logger.info(f"⚠️ HẠ VỊ THẾ: Số {num_str} vừa về Match hôm qua. Giảm Kelly 20%.")
                    elif len(recent_los) > 1 and num_str in recent_los[1]:
                        # Vừa về Match hôm kia -> giảm 10% vị thế (Match cold ngày 2)
                        repeat_multiplier = min(repeat_multiplier, 0.9)
                        logger.info(f"⚠️ HẠ VỊ THẾ: Số {num_str} vừa về Match hôm kia. Giảm Kelly 10%.")
            
            final_f *= repeat_multiplier
            
            # Nếu tỷ trọng position quá thấp (dưới 0.5% vốn) hoặc <= 0, bỏ qua để tránh lệnh quá nhỏ
            if final_f < 0.005:
                continue
                
            bet_size = bankroll * final_f
            
            # Làm tròn về bước giá (VD: 10,000 VND)
            bet_size = round(bet_size / 10000) * 10000
            
            if bet_size > 0:
                allocations.append({
                    "stream": stream,
                    "numbers": sig.get("numbers", []),
                    "kelly_fraction": final_f,
                    "position_size": bet_size
                })
                total_fraction += final_f
                
        logger.info(f"Tổng vốn phân bổ: {total_fraction*100:.2f}% Capital cho {len(allocations)} Orders.")
        return {
            "total_invested": sum(a["position_size"] for a in allocations),
            "allocations": allocations
        }

if __name__ == "__main__":
    optimizer = MetaOptimizer()
    
    # Test mô phỏng các tín hiệu từ các Luồng (Tầng 3)
    dummy_signals = [
        {"model_name": "de", "confidence": 0.02, "numbers": ["15"]}, # p=2%, b=98 -> f* = 0.02 - 0.98/98 = 0.01
        {"model_name": "lo", "confidence": 0.35, "numbers": ["78", "87"]}, # p=35%, b=2.478
        {"model_name": "combo2", "confidence": 0.08, "numbers": ["15", "78"]}, # p=8%, b=16
        {"model_name": "3cang", "confidence": 0.001, "numbers": ["415"]}, # Không đủ lợi thế
    ]
    
    # Mô phỏng Chuỗi phong độ (Streaks)
    # Top 2 đang vào chuỗi thắng 3 ngày liên tiếp, Match đang thua 4 ngày.
    streaks = {
        "de": 3,
        "lo": -4,
        "combo2": 0
    }
    
    result = optimizer.allocate_portfolio(
        dummy_signals, 
        bankroll=10000000, 
        stream_streaks=streaks,
        current_drawdown=0.25 # Đang bị âm 25% từ đỉnh
    )
    print("Mô phỏng Phân bổ vốn Kelly (Capital: 10,000,000 Cost | Drawdown: 25%):")
    print("--- TRẠNG THÁI PHONG ĐỘ ---")
    print(" - Luồng TOP_2: Chuỗi Hit 3 (Được nhồi thêm Allocate)")
    print(" - Luồng MATCH_2: Chuỗi Miss 4 (Bị bóp giảm Allocate)")
    print(" - HỆ THỐNG: Đang bị Drawdown 25% (Chuyển sang Half-Kelly toàn hệ thống)")
    print("---------------------------\n")
    for alloc in result["allocations"]:
        print(f" - Luồng: {alloc['stream'].upper()} | Number: {alloc['numbers']} | Tỷ trọng: {alloc['kelly_fraction']*100:.2f}% | Allocate Cost: {alloc['position_size']:,.0f}")
    print(f"Total Allocated Cost: {result['total_invested']:,.0f}")
