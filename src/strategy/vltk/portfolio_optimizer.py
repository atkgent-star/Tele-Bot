import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class PortfolioOptimizer:
    """
    Layer 3: Portfolio Sizing & Position Router
    Tích hợp Fractional Kelly, Định tuyến vị thế (Match, Top, Combo) và Chốt chặn rủi ro (Drawdown Guard).
    """

    def __init__(self, initial_capital: float = 10000000.0, max_drawdown_limit: float = 0.20):
        self.initial_capital = initial_capital
        self.current_capital = initial_capital
        self.peak_capital = initial_capital
        self.max_drawdown_limit = max_drawdown_limit
        self.drawdown_triggered = False
        self.cooldown_days = 0  # Đếm số ngày tạm ngưng giao dịch

    def check_drawdown_guard(self, capital: float) -> bool:
        """Kiểm tra xem hệ thống có bị sụt giảm tài sản quá 20% từ đỉnh không"""
        if capital > self.peak_capital:
            self.peak_capital = capital
        
        drawdown = (self.peak_capital - capital) / self.peak_capital
        if drawdown >= self.max_drawdown_limit:
            if not self.drawdown_triggered:
                self.drawdown_triggered = True
                self.cooldown_days = 1
                logger.warning(f"🚨 DRAWDOWN GUARD TRIGGERED! Sụt giảm tài sản {round(drawdown * 100, 2)}% vượt ngưỡng cho phép ({self.max_drawdown_limit * 100}%). Ngưng giao dịch!")
            else:
                self.cooldown_days += 1
                # Cooldown 7 ngày: Sau 7 ngày quan sát không vào lệnh, reset đỉnh tài sản để giao dịch lại với quy mô vốn nhỏ hơn
                if self.cooldown_days >= 7:
                    logger.info(f"🔄 Hết thời gian Cooldown 7 ngày. Reset đỉnh tài sản về mức hiện tại ({round(capital/1000, 1)}k) để tái cấu trúc danh mục.")
                    self.peak_capital = capital
                    self.drawdown_triggered = False
                    self.cooldown_days = 0
        else:
            self.drawdown_triggered = False
            self.cooldown_days = 0
            
        return self.drawdown_triggered

    def calculate_fractional_kelly_size(self, confidence: float, win_rate_7d: float = 0.42) -> float:
        """
        Tính toán tỷ lệ Kelly phân số (Tenth-Kelly: 1/10 Kelly để bảo toàn vốn tối đa).
        """
        base_p = 0.215
        p = base_p + (confidence / 100.0) * (win_rate_7d - base_p)
        p = max(0.0, min(1.0, p))
        
        b = 2.478  # Odds Match 2 miền Bắc (Allocate 23 hit 80)
        q = 1.0 - p
        
        # Công thức Kelly tiêu chuẩn: K = p - q / b
        kelly_f = p - (q / b)
        
        # Tenth-Kelly (1/10 Kelly) cực kỳ an toàn
        tenth_kelly = max(0.0, kelly_f * 0.10)
        
        # Giới hạn tối đa 2.5% tổng vốn cho 1 con số
        return min(0.025, tenth_kelly)

    def route_positions(self, consensus_results: List[Dict[str, Any]], capital: float) -> Dict[str, Any]:
        """
        Phân bổ vị thế: Định tuyến lệnh Match, Top, Combo dựa trên Độ Đồng Thuận
        """
        self.current_capital = capital
        
        # 1. Chốt chặn rủi ro (Drawdown Guard)
        if self.check_drawdown_guard(capital):
            return {
                "action": "OBSERVE",
                "reason": "Drawdown Guard Active (>20% loss from peak)",
                "portfolio": [],
                "total_bet_amount": 0.0
            }

        portfolio = []
        total_bet_amount = 0.0
        
        # Phân loại và chốt số Match
        # Sắp xếp số theo confidence giảm dần
        candidates = sorted(consensus_results, key=lambda x: x["confidence"], reverse=True)
        
        bet_candidates = []
        for cand in candidates:
            # Điều kiện Allocate Match: Confidence >= 60%
            if cand["confidence"] >= 60.0:
                bet_candidates.append(cand)

        # 2. Xây dựng vị thế MATCH - Sử dụng Fixed Unit Sizing tuyến tính để tránh nhiễu Kelly
        # Quy tắc: 1 điểm Match (23,000đ) cho mỗi 5,000,000đ vốn hiện tại để bảo toàn tài sản
        base_points = max(1, int(capital / 5000000.0))
        
        for cand in bet_candidates:
            points = base_points
            bet_amount = points * 23000
            total_bet_amount += bet_amount
            portfolio.append({
                "number": cand["number"],
                "type": "MATCH2",
                "points": points,
                "bet_amount": bet_amount,
                "confidence": cand["confidence"],
                "voted_by": cand["voted_by"]
            })

        # 3. Tạm thời tắt TOP và COMBO để bảo toàn lợi thế toán học của Match
        # (Giải thích: Tỷ lệ ăn của Top/Combo thực tế có biên lợi nhuận âm cực kỳ sâu so với Match)

        return {
            "action": "BET" if len(portfolio) > 0 else "OBSERVE",
            "reason": "Drawdown Guard OK. Fixed Portfolio generated.",
            "portfolio": portfolio,
            "total_bet_amount": total_bet_amount
        }
