import json
import os
from datetime import datetime
from typing import List

class StakeAuditLog:
    """
    Gap 4: Stake Audit Log
    Bản ghi kiểm toán không thể xóa (Immutable Append-Only Log) cho mọi quyết định xuống tiền (Stake).
    Phục vụ truy vết rủi ro khi có lệnh thua bất thường.
    """
    def __init__(self, log_path="logs/stake_audit.jsonl"):
        self.log_path = log_path
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)

    def log_decision(
        self, 
        date_str: str,
        regime: str, 
        signals: List[str], 
        base_confidence: float,
        multiplier_applied: float,
        final_confidence: float,
        kelly_fraction: float,
        bet_amount: float,
        top_agents_voted: List[str]
    ):
        """
        Ghi nhận một chữ ký quyết định đầu tư.
        """
        record = {
            "timestamp": datetime.now().isoformat(),
            "target_date": date_str,
            "market_regime": regime,
            "decision": {
                "signals": signals,
                "confidence_metrics": {
                    "base": base_confidence,
                    "regime_multiplier": multiplier_applied,
                    "final_adjusted": final_confidence
                },
                "capital_allocation": {
                    "kelly_fraction": kelly_fraction,
                    "amount_vnd": bet_amount
                },
                "consensus_from": top_agents_voted
            }
        }
        
        # Dùng định dạng JSONL (JSON Lines) để đảm bảo Append-Only nhanh và không hỏng file
        with open(self.log_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')
