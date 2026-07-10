import json
import os

def compute_initial_lose_streak_thresholds(
    baseline_audit_path: str = "cache/baseline_audit_sprint42.json",
    tightening_factor: float = 0.70,
    output_path: str = "src/config/outer_gate_thresholds_sprint42.json"
):
    """
    Tính MAX_ALLOWED_LOSE_STREAK ban đầu cho từng stream dựa trên
    số liệu baseline thực tế, KHÔNG dùng giá trị tùy ý cố định.

    Logic: threshold_initial = baseline_max_lose_streak * tightening_factor
    """
    if not os.path.exists(baseline_audit_path):
        print(f"File {baseline_audit_path} không tồn tại!")
        return

    with open(baseline_audit_path, "r", encoding="utf-8") as f:
        baseline = json.load(f)

    thresholds = {}
    for stream, metrics in baseline.get("streams", {}).items():
        baseline_streak = metrics.get("max_lose_streak", 30)
        # Bắt đầu siết dần 30% so với baseline. Đảm bảo floor tối thiểu là 10.
        initial_threshold = max(10, int(baseline_streak * tightening_factor))
        thresholds[stream] = initial_threshold

    # Đảm bảo thư mục tồn tại
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(thresholds, f, indent=4, ensure_ascii=False)
        
    print(f"Created config at: {output_path}")
    print(json.dumps(thresholds, indent=2))

if __name__ == "__main__":
    compute_initial_lose_streak_thresholds()
