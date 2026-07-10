import json
import glob
from pathlib import Path
import pandas as pd

def verify_audit_log_freshness():
    errors = []
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_files:
        return ["Không tìm thấy file audit log nào."]

    for f in audit_files:
        with open(f, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
        if len(lines) < 2:
            continue
            
        first_trade = json.loads(lines[1])
        required_fields = {"bankroll_before", "bankroll_after", "drawdown_pct"}
        missing = required_fields - set(first_trade.keys())
        if missing:
            errors.append(
                f"{f}: THIẾU trường {missing}. File này tạo TRƯỚC Task DS-1 — cần retrain lại."
            )
    return errors

def verify_a_allocator_feature_source():
    a_model_meta = Path("cache/models/a_allocator_latest_pkl_meta.json")
    # pkl_meta da bi xoa, chuyen sang ubj, nhung neu con file ubj thi lay timestamp file ubj
    ubj_path = Path("cache/models/a_allocator_latest.ubj")
    
    if not ubj_path.exists():
        return ["A_Allocator model không tồn tại — chưa train."]

    a_trained_at = ubj_path.stat().st_mtime
    
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_files:
        return ["Không có audit files"]
        
    newest_audit_mtime = max(Path(f).stat().st_mtime for f in audit_files)

    if a_trained_at < newest_audit_mtime:
        return [
            "A_Allocator được train TRƯỚC KHI audit log mới nhất được tạo. "
            "Cần retrain lại A_Allocator SAU KHI M1/M2/M3/M8 retrain xong."
        ]
    return []

if __name__ == "__main__":
    all_errors = verify_audit_log_freshness() + verify_a_allocator_feature_source()
    if all_errors:
        print("[VERIFY FAIL]")
        for e in all_errors:
            print(f"  ✗ {e}")
        raise SystemExit(1)
    else:
        print("[VERIFY PASS] Thứ tự retrain đúng, dữ liệu nhất quán.")
