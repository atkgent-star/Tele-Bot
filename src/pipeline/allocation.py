import logging
from src.strategy.expert_divergence_scanner import ExpertDivergenceScanner
from src.strategy.antisniper_state import DynamicAntiSniper

logger = logging.getLogger(__name__)

class Module1Allocator:
    """
    Trình phân bổ vốn. Kết hợp Divergence Score để chỉnh Kelly Fraction.
    """
    
    def __init__(self):
        self.scanner = ExpertDivergenceScanner()
        self.anti_sniper = DynamicAntiSniper()
        
    def calculate_final_kelly_multiplier(self, proba_m1: float, proba_m2: float, proba_m3: float, stream_name: str = "match2") -> float:
        """
        COMP-D: Áp dụng Kelly Multiplier (0.0 -> 2.0).
        """
        # 1. Đo lường sự bất đồng
        divergence = self.scanner.compute_divergence_score(proba_m1, proba_m2, proba_m3)
        logger.info(f"Divergence Score = {divergence:.4f}")
        
        multiplier = 1.0
        
        # 2. Xử lý phân kỳ (Divergence -> Anti-Sniper)
        if divergence > 0.3:
            logger.warning("Phân kỳ cao giữa các mô hình. Giảm vốn cấp phát.")
            # Khi bất đồng cao, vốn giảm tuyến tính (hoặc bậc 2) theo độ lệch
            multiplier = max(0.0, 1.0 - (divergence - 0.3) * 2) 
            
        # 3. Xử lý đồng thuận (Convergence -> Amplifier)
        elif divergence < 0.1:
            logger.info("Mô hình đồng thuận cao. Kích hoạt Amplifier.")
            # Khi đồng ý cao, thưởng vốn lên tối đa 1.5x
            multiplier = min(1.5, 1.0 + (0.1 - divergence) * 5)
            
        # 4. Áp dụng Anti-Sniper Penalty
        # Vì M1, M2, M3 kết hợp nên ta tính Penalty tổng hợp theo trọng số của Model
        m1_penalty = self.anti_sniper.get_repricing_multiplier(f"m1_{stream_name}")
        m2_penalty = self.anti_sniper.get_repricing_multiplier(f"m2_{stream_name}")
        m3_penalty = self.anti_sniper.get_repricing_multiplier(f"m3_{stream_name}")
        
        # Trọng số của từng Model
        w = self.scanner.weights
        avg_penalty = (w.get("m1", 0.33) * m1_penalty + 
                       w.get("m2", 0.33) * m2_penalty + 
                       w.get("m3", 0.33) * m3_penalty)
                       
        final_multiplier = multiplier * avg_penalty
        logger.info(f"Anti-Sniper Avg Penalty: {avg_penalty:.4f} -> Final Kelly Multiplier: {final_multiplier:.4f}")
        
        return final_multiplier
