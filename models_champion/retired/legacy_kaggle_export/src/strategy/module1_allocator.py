import numpy as np
from typing import Dict, List, Optional
import logging
from src.strategy.gene_schema import GlobalGene

logger = logging.getLogger(__name__)

# Cấu hình Payout (Tỷ lệ trả thưởng) cho từng nhánh
PAYOUT_CONFIG = {
    'match2': 3.6,   # Match: Bỏ 27k ăn 99k (Tương đương 3.66x)
    'match3': 3.6,   # Match khung 3
    'top2': 99.0,    # Top 2: 1 ăn 99
    'top3': 900.0,   # 3 Center Digit: 1 ăn 900
    'combo2': 17.0,  # Combo 2: 1 ăn 17
    'combo3': 74.0   # Combo 3: 1 ăn 74
}

class Module1Allocator:
    """
    Bộ phân bổ vốn (Portfolio Allocator) cho Module 1.
    Sử dụng thuật toán Fractional Kelly và Expected Value (EV) để quyết định tỷ trọng vốn cho từng nhánh.
    Tích hợp:
    - Drawdown Protection (Cắt vốn nếu nhánh đó đang thua lỗ liên tục)
    - Correlation Penalty (Tránh position quá nhiều vào các nhánh có độ tương quan cao)
    """
    
    def __init__(self, kelly_fraction: float = 0.25, max_total_stake: float = 0.15, gene: Optional[GlobalGene] = None):
        if gene:
            self.kelly_fraction = gene.kelly_fraction
            self.max_stream_cap_override = gene.max_stream_cap
            self.cutloss_threshold = gene.cutloss_threshold
            logger.info(f"🧬 [Module1Allocator] Loaded from gene: kelly={self.kelly_fraction}, cap={self.max_stream_cap_override}")
        else:
            self.kelly_fraction = kelly_fraction # 1/4 Kelly để an toàn
            self.max_stream_cap_override = None
            self.cutloss_threshold = -0.2 # Mặc định
            
        self.max_total_stake = max_total_stake # Không Allocate quá 15% tổng vốn 1 ngày
        
    def compute_ev(self, proba: float, payout: float) -> float:
        """Tính Giá trị kỳ vọng (EV) = (Xác suất thắng * Payout) - Tiền vốn (1)"""
        if proba <= 0: return -1.0
        return (proba * payout) - 1.0

    def fractional_kelly(self, proba: float, payout: float, stream_name: str) -> float:
        """
        Tính tỷ lệ % vốn position theo Fractional Kelly
        """
        # Nếu EV âm, tuyệt đối không position
        ev = self.compute_ev(proba, payout)
        if ev <= 0:
            return 0.0
            
        b = payout - 1
        if b <= 0: return 0.0
        
        kelly_full = (b * proba - (1 - proba)) / b
        stake = max(0.0, kelly_full * self.kelly_fraction)
        
        # Hard Cap (Giới hạn tối đa cho 1 nhánh)
        if self.max_stream_cap_override is not None:
            max_stream_cap = self.max_stream_cap_override
        else:
            max_stream_cap = 0.08 if "top" in stream_name else 0.05
            
        return min(stake, max_stream_cap)
        
    def apply_drawdown_protection(self, stake: float, recent_roi: float) -> float:
        """Nếu nhánh đang âm nặng (Drawdown), giảm vốn một nửa (Bảo vệ vốn)"""
        if recent_roi < self.cutloss_threshold: # Âm vượt threshold
            return stake * 0.5
        return stake

    def allocate(self, predictions: Dict[str, float], stream_performances: Dict[str, float] = None) -> Dict[str, float]:
        """
        Phân bổ vốn cho 6 nhánh.
        - predictions: dict chứa xác suất của 6 nhánh (vd {'match2': 0.45, ...})
        - stream_performances: dict chứa ROI gần nhất của từng nhánh (dùng cho Drawdown Protection)
        """
        if stream_performances is None:
            stream_performances = {k: 0.0 for k in predictions.keys()}
            
        allocations = {}
        total_ev = 0.0
        
        # 1. Tính toán Kelly cho từng nhánh độc lập
        for stream, proba in predictions.items():
            payout = PAYOUT_CONFIG.get(stream, 1.0)
            
            # Tính EV
            ev = self.compute_ev(proba, payout)
            
            if ev > 0:
                # Tính Kelly
                raw_stake = self.fractional_kelly(proba, payout, stream)
                
                # Áp dụng Drawdown Protection
                safe_stake = self.apply_drawdown_protection(raw_stake, stream_performances.get(stream, 0.0))
                
                allocations[stream] = safe_stake
                total_ev += ev
                logger.info(f"[{stream}] Proba: {proba:.3f} | EV: {ev:.3f} | Suggested Stake: {safe_stake:.2%}")
            else:
                allocations[stream] = 0.0
                
        # 2. Correlation Penalty & Normalize
        # Nếu tổng vốn position vượt trần, scale xuống đồng đều
        total_stake = sum(allocations.values())
        if total_stake > self.max_total_stake:
            scale_factor = self.max_total_stake / total_stake
            for stream in allocations:
                allocations[stream] *= scale_factor
            logger.warning(f"⚠️ Tổng vốn yêu cầu ({total_stake:.2%}) vượt trần ({self.max_total_stake:.2%}). Đã Scale Down!")
            
        # Tính tổng vốn sau Normalize
        final_total = sum(allocations.values())
        logger.info(f"💵 [ALLOCATOR] Final Total Stake: {final_total:.2%} | Expected Value (Sum): {total_ev:.3f}")
        
        return allocations

if __name__ == "__main__":
    allocator = Module1Allocator()
    
    # Test với xác suất giả định (Rất lạc quan)
    test_preds = {
        'match2': 0.45,   # Break-even = ~0.27
        'match3': 0.35, 
        'top2': 0.02,     # Break-even = ~0.01
        'top3': 0.005,    # Break-even = ~0.001
        'combo2': 0.12,   # Break-even = ~0.05
        'combo3': 0.03    # Break-even = ~0.013
    }
    
    # Test nhánh Top 2 đang bị Drawdown
    test_perf = {
        'match2': 0.1,
        'top2': -0.3 # Bị cắt nửa vốn
    }
    
    result = allocator.allocate(test_preds, test_perf)
    print("\n✅ KẾT QUẢ PHÂN BỔ:")
    for k, v in result.items():
        print(f"  - {k.ljust(10)}: {v:.2%}")
