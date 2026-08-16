import os
import glob
import logging

logger = logging.getLogger(__name__)

from src.mlops.champion_smoke_test import smoke_test_champion

class Verdict:
    def __init__(self, passed: bool, reason: str, summary: str):
        self.passed = passed
        self.reason = reason
        self.summary = summary

def evaluate_champion_candidate(candidate_path: str, champion_dir: str = "models_champion") -> Verdict:
    """
    Quality Gate: Kiểm tra smoke test + PnL của candidate với champion hiện tại.
    candidate_path: Tên file dạng MB_m1_match2_win_1500000.json
    """
    fname = os.path.basename(candidate_path)
    
    if "win_" not in fname:
        return Verdict(False, "Filename không chứa PnL (win_)", "Invalid format")

    # 1. Run Champion Smoke Test
    smoke_passed, smoke_reason = smoke_test_champion(candidate_path)
    if not smoke_passed:
        return Verdict(False, f"Smoke test failed: {smoke_reason}", "Smoke test error")
        
    try:
        # Ví dụ: MB_m1_match2_win_1500000.json -> lấy 1500000
        pnl_str = fname.split("win_")[1].split(".")[0].split("_")[0]
        candidate_pnl = int(pnl_str)
    except:
        return Verdict(False, "Không thể parse PnL từ tên file", "Parse error")
        
    # Tìm model champion hiện tại của cùng luồng
    # Lấy prefix, ví dụ: MB_m1_match2
    prefix = fname.split("win_")[0]
    
    current_champions = glob.glob(os.path.join(champion_dir, f"{prefix}win_*.*"))
    current_champions = [f for f in current_champions if f.endswith(('.json', '.ubj', '.pkl', '.joblib'))]
    
    best_current_pnl = 0
    for champ in current_champions:
        try:
            c_pnl = int(os.path.basename(champ).split("win_")[1].split(".")[0].split("_")[0])
            if c_pnl > best_current_pnl:
                best_current_pnl = c_pnl
        except:
            pass
            
    if candidate_pnl > best_current_pnl:
        return Verdict(True, "", f"PnL {candidate_pnl:,} > Current Best {best_current_pnl:,}")
    else:
        return Verdict(False, f"PnL {candidate_pnl:,} <= Current Best {best_current_pnl:,}", "Not improvement")


