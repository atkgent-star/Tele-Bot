import glob
import json
import pandas as pd

MIN_YEARS_REQUIRED = 3
MAX_GAP_DAYS = 30

def check_audit_completeness() -> dict:
    results = {}
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_files:
        print("Không tìm thấy file audit log nào.")
        return {}
        
    for f in audit_files:
        # Tên file thường có dạng: cb2_meta_cb2_meta_match2_oos_audit.jsonl, 
        # m1_match2_latest_oos_audit.jsonl, v.v.
        stream = f.split("/")[-1].replace("\\", "/").split("/")[-1].split("_oos")[0]
        with open(f, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
            if len(lines) <= 1:
                results[stream] = {"pass": False, "reason": "Audit log rỗng"}
                continue
                
            data_lines = [json.loads(l) for l in lines[1:]]  # Bỏ header
            
        if not data_lines:
            results[stream] = {"pass": False, "reason": "Không có dữ liệu"}
            continue

        try:
            dates = sorted(pd.to_datetime([t["date"] for t in data_lines]))
            span_years = (dates[-1] - dates[0]).days / 365.25
            
            # Tính gap giữa các ngày giao dịch liên tiếp
            # Lưu ý: Hệ thống có thể không trade mọi ngày, gap = số ngày không có trade trong log
            gaps = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
            max_gap = max(gaps) if gaps else 0

            passed = span_years >= MIN_YEARS_REQUIRED and max_gap <= MAX_GAP_DAYS
            results[stream] = {
                "pass": passed,
                "span_years": round(span_years, 2),
                "max_gap_days": max_gap,
            }
        except Exception as e:
            results[stream] = {"pass": False, "reason": f"Lỗi xử lý ngày: {e}"}

    return results

if __name__ == "__main__":
    res = check_audit_completeness()
    
    all_pass = True
    print(f"{'Stream':<30} | {'Pass':<5} | {'Span (Y)':<10} | {'Max Gap (D)':<15}")
    print("-" * 65)
    for stream, metrics in res.items():
        if not metrics["pass"]:
            all_pass = False
        if "reason" in metrics:
            print(f"{stream:<30} | {str(metrics['pass']):<5} | {metrics['reason']}")
        else:
            print(f"{stream:<30} | {str(metrics['pass']):<5} | {metrics['span_years']:<10.2f} | {metrics['max_gap_days']:<15}")
            
    print("-" * 65)
    if all_pass:
        print("[VERIFY PASS] Tất cả các audit log đều đủ dữ liệu.")
    else:
        print("[VERIFY FAIL] Có audit log chưa đủ dữ liệu hoặc gap quá lớn.")
