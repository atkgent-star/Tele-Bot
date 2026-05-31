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
        
        # Load bảng tỷ lệ cược (Odds) từ file config
        config_path = os.path.join(os.path.dirname(__file__), "config", "odds.json")
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                self.odds_table = json.load(f)
        except Exception as e:
            logger.warning(f"Không tìm thấy {config_path}, sử dụng Odds mặc định. Lỗi: {e}")
            self.odds_table = {
                "de": 98.0,
                "lo": 3.478,
                "3cang": 959.0,
                "xien2": 16.0,
                "xien3": 73.0,
                "news": 2.478
            }
        
    def calculate_kelly(self, win_rate: float, odds: float) -> float:
        """
        Tính toán Tỷ lệ Kelly.
        f* = p - (q / b)
        :param win_rate: Xác suất thắng (p)
        :param odds: Tỷ lệ ăn (b)
        :return: Tỷ lệ phần trăm vốn nên cược.
        """
        p = win_rate
        q = 1.0 - p
        
        if p == 0 or odds == 0:
            return 0.0
            
        f_star = p - (q / odds)
        
        # Nếu f* <= 0, tức là lợi thế thuộc về Nhà cái, KHÔNG ĐÁNH (return 0)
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
            
            # Nếu tín hiệu quá nhiễu hoặc Kelly <= 0, bỏ qua
            if final_f <= 0:
                continue
                
            bet_size = bankroll * final_f
            
            # Làm tròn về bước giá (VD: 10,000 VND)
            bet_size = round(bet_size / 10000) * 10000
            
            if bet_size > 0:
                allocations.append({
                    "stream": stream,
                    "numbers": sig.get("numbers", []),
                    "kelly_fraction": kelly_f,
                    "bet_amount": bet_size
                })
                total_fraction += kelly_f
                
        logger.info(f"Tổng vốn phân bổ: {total_fraction*100:.2f}% Bankroll cho {len(allocations)} lệnh.")
        return {
            "total_invested": sum(a["bet_amount"] for a in allocations),
            "allocations": allocations
        }

if __name__ == "__main__":
    optimizer = MetaOptimizer()
    
    # Test mô phỏng các tín hiệu từ các Luồng (Tầng 3)
    dummy_signals = [
        {"model_name": "de", "confidence": 0.02, "numbers": ["15"]}, # p=2%, b=98 -> f* = 0.02 - 0.98/98 = 0.01
        {"model_name": "lo", "confidence": 0.35, "numbers": ["78", "87"]}, # p=35%, b=2.478
        {"model_name": "xien2", "confidence": 0.08, "numbers": ["15", "78"]}, # p=8%, b=16
        {"model_name": "3cang", "confidence": 0.001, "numbers": ["415"]}, # Không đủ lợi thế
    ]
    
    # Mô phỏng Chuỗi phong độ (Streaks)
    # Đề đang vào chuỗi thắng 3 ngày liên tiếp, Lô đang thua 4 ngày.
    streaks = {
        "de": 3,
        "lo": -4,
        "xien2": 0
    }
    
    result = optimizer.allocate_portfolio(
        dummy_signals, 
        bankroll=10000000, 
        stream_streaks=streaks,
        current_drawdown=0.25 # Đang bị âm 25% từ đỉnh
    )
    print("Mô phỏng Phân bổ vốn Kelly (Bankroll: 10,000,000 VND | Drawdown: 25%):")
    print("--- TRẠNG THÁI PHONG ĐỘ ---")
    print(" - Luồng ĐỀ: Chuỗi thắng 3 (Được nhồi thêm lệnh)")
    print(" - Luồng LÔ: Chuỗi thua 4 (Bị bóp giảm lệnh)")
    print(" - HỆ THỐNG: Đang bị Drawdown 25% (Chuyển sang Half-Kelly toàn hệ thống)")
    print("---------------------------\n")
    for alloc in result["allocations"]:
        print(f" - Luồng: {alloc['stream'].upper()} | Số: {alloc['numbers']} | Tỷ trọng: {alloc['kelly_fraction']*100:.2f}% | Tiền cược: {alloc['bet_amount']:,.0f} VND")
    print(f"Tổng cược: {result['total_invested']:,.0f} VND")
