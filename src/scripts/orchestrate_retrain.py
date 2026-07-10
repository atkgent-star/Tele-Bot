import os
import sys
import glob
import json
import argparse
import subprocess
from pathlib import Path

# Add project root to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.dinhso_engine import TRAINER_SCRIPT_MAP
from src.config.gene_schema import INITIAL_BANKROLL

def check_audit_completeness(min_days=1000):
    """
    Quét thư mục models_champion để tìm các file oos_audit.jsonl.
    Trả về danh sách các model_id CẦN ĐƯỢC RETRAIN (chưa đủ min_days).
    """
    needs_retrain = []
    
    # Chúng ta ưu tiên chạy các Base Streams trước (M1, M2, M3)
    base_models = [m for m in TRAINER_SCRIPT_MAP.keys() if m.startswith(("m1_", "m2_", "m3_"))]
    
    for model_id in base_models:
        audit_files = glob.glob(f"models_champion/*{model_id}*_oos_audit.jsonl")
        
        # Nếu chưa có file nào, chắc chắn phải retrain
        if not audit_files:
            needs_retrain.append(model_id)
            continue
            
        # Lấy file mới nhất
        latest_audit = max(audit_files, key=os.path.getmtime)
        
        try:
            with open(latest_audit, "r", encoding="utf-8") as f:
                lines = f.readlines()
                # Trừ đi dòng header
                trade_count = len(lines) - 1
                
                if trade_count < min_days:
                    print(f"[INFO] {model_id} chỉ có {trade_count} trades (< {min_days}). Đưa vào danh sách.")
                    needs_retrain.append(model_id)
                else:
                    print(f"[OK] {model_id} đã có {trade_count} trades. Đạt chuẩn sinh tồn.")
        except Exception as e:
            print(f"[WARN] Lỗi khi đọc {latest_audit} của {model_id}: {e}")
            needs_retrain.append(model_id)
            
    # Meta Streams (M8, A_Allocator) LUÔN được retrain sau cùng nếu có bất kỳ Base stream nào thay đổi
    # hoặc nếu chúng chưa đủ chuẩn. Tạm thời M8 và A_Allocator được đẩy vào đuôi danh sách.
    meta_models = ["m8_consensus", "a_allocator"]
    for m in meta_models:
        if m in TRAINER_SCRIPT_MAP:
            needs_retrain.append(m)
            
    return needs_retrain

def orchestrate_retrain(dry_run=False, time_budget=3600):
    """
    Chạy tự động quá trình Retrain WFO cho các model thiếu dữ liệu.
    """
    print(f"\n{'='*50}")
    print("🚀 BẮT ĐẦU ORCHESTRATOR SPRINT 43")
    print(f"Bankroll Cấu Hình: {INITIAL_BANKROLL:,.0f}")
    print(f"{'='*50}\n")
    
    pending_models = check_audit_completeness(min_days=1000)
    
    if not pending_models:
        print("✅ Tất cả các models đã đạt đủ dữ liệu sinh tồn (> 1000 ngày). Không cần retrain.")
        return 0
        
    print(f"\n📋 DANH SÁCH CẦN RETRAIN ({len(pending_models)} models):")
    for idx, m in enumerate(pending_models):
        print(f"  {idx+1}. {m}")
        
    if dry_run:
        print("\n[DRY RUN] Đã hoàn tất kiểm tra. Thoát.")
        return 0
        
    print("\n🔥 BẮT ĐẦU CHẠY THẬT...\n")
    
    # Thiết lập biến môi trường an toàn chống OOM
    custom_env = os.environ.copy()
    custom_env["PYTHONIOENCODING"] = "utf-8"
    custom_env["PYTHONPATH"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    
    for idx, model_id in enumerate(pending_models):
        script_path = TRAINER_SCRIPT_MAP.get(model_id)
        if not script_path:
            print(f"⚠️ Không tìm thấy script cho {model_id}. Bỏ qua.")
            continue
            
        print(f"\n[{idx+1}/{len(pending_models)}] Đang retrain: {model_id} ...")
        
        # Build command args
        module_name = script_path.replace('.py', '').replace('/', '.').replace('\\', '.')
        cmd_args = [sys.executable, "-m", module_name, "--budget", str(time_budget)]
        
        parts = model_id.split("_")
        if parts[0] in ("m1", "m2", "m3"):
            cmd_args.extend(["--module", parts[0]])
            
        # Execute in subprocess to guarantee memory release (Fault Tolerance)
        try:
            print(f"Command: {' '.join(cmd_args)}")
            result = subprocess.run(
                cmd_args,
                env=custom_env,
                check=True
            )
            print(f"✅ {model_id} Hoàn tất thành công.")
        except subprocess.CalledProcessError as e:
            print(f"❌ {model_id} FAILED (Crash/OOM) với exit code {e.returncode}. Chuyển sang stream tiếp theo.")
        except Exception as e:
            print(f"❌ {model_id} Lỗi hệ thống: {e}")
            
    print("\n🎉 ORCHESTRATOR ĐÃ HOÀN TẤT TOÀN BỘ QUÁ TRÌNH.")
    return 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Retrain Orchestrator Sprint 43")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ in ra các stream cần chạy, không chạy thật")
    parser.add_argument("--budget", type=int, default=3600, help="Time budget (giây) cho mỗi model")
    args = parser.parse_args()
    
    sys.exit(orchestrate_retrain(dry_run=args.dry_run, time_budget=args.budget))
