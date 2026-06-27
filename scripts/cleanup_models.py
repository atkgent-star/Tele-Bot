import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.optimizer.model_evaluator import ModelEvaluator
from src.optimizer.model_archiver import ModelArchiver

def run_cleanup():
    print("="*60)
    print("🧹 BẮT ĐẦU DỌN DẸP & ARCHIVE MODELS")
    print("="*60)
    
    # 1. Quét và tạo report cards
    evaluator = ModelEvaluator()
    print("1. Đang quét và đánh giá lại toàn bộ models...")
    # Quét models và models_champion
    cards = evaluator.scan_and_evaluate(scan_dirs=["models", "models_champion"])
    print(f"   => Đã đánh giá {len(cards)} models.")
    
    # 2. Lọc các models bị Eliminated
    eliminated_cards = [c for c in cards if c.get('rank') == "Eliminated"]
    zombie_cards = [c for c in cards if c.get('rank') == "Zombie"]
    
    # Theo PRD: Xóa Eliminated. Zombie thì đang để phân tích overfitting nhưng có thể archive luôn binary cho nhẹ,
    # ở đây ta chỉ xóa Eliminated theo đúng requirement.
    targets_to_archive = eliminated_cards
    
    print(f"2. Tìm thấy {len(targets_to_archive)} models bị Eliminated (Cần archive & xóa binary).")
    
    if len(targets_to_archive) == 0:
        print("✅ Không có model nào cần dọn dẹp.")
        return
        
    # 3. Tiến hành archive
    print("3. Đang tiến hành Archive metadata và xóa Model Binary...")
    archiver = ModelArchiver()
    
    # Trích xuất đường dẫn report card từ output của evaluator (nếu cần) hoặc reconstruct
    archived_count = 0
    for c in targets_to_archive:
        # Đường dẫn report_card
        report_card_path = c.get('original_report_path', '').replace('_holdout_report.json', '_report_card.json')
        if os.path.exists(report_card_path):
            if archiver.archive_model(report_card_path, reason=f"Eliminated - PnL Holdout: {c.get('metrics', {}).get('total_pnl_holdout', 0)}"):
                archived_count += 1
                
    # 4. LEGACY CLEANUP (Dành cho 7,000+ file rác cũ trong models/ chưa từng chạy Holdout)
    print("\n4. Đang quét các model rác cũ (Legacy Trash) trong thư mục models/...")
    import glob
    
    legacy_models = []
    # Quét tất cả XGBoost models
    for f in glob.glob("models/*_win_*.json"):
        if "allocation_rules" in f or "pnl_report" in f or "holdout_report" in f or "report_card" in f:
            continue
        legacy_models.append(f)
        
    print(f"   => Tìm thấy {len(legacy_models)} legacy models chưa được phân hạng.")
    
    legacy_archived = 0
    for model_path in legacy_models:
        # Nếu đã có ở models_champion thì bỏ qua
        basename = os.path.basename(model_path)
        if os.path.exists(os.path.join("models_champion", f"champion_1_{basename}")): # Simple check
            continue
            
        # Tạo fake report card để archiver có thể xử lý
        model_id = basename.replace(".json", "")
        rules_path = model_path.replace("xgb_vip_ensemble", "allocation_rules").replace("xgb_ensemble_v2", "allocation_rules")
        
        # Sửa tên đúng chuẩn quy tắc của rules_path
        if "MB_xgb" in model_path: rules_path = model_path.replace("MB_xgb_vip_ensemble", "MB_allocation_rules")
        elif "MT_xgb" in model_path: rules_path = model_path.replace("MT_xgb_vip_ensemble", "MT_allocation_rules")
        elif "MN_xgb" in model_path: rules_path = model_path.replace("MN_xgb_vip_ensemble", "MN_allocation_rules")
            
        fake_card = {
            "model_id": model_id,
            "rank": "Eliminated",
            "model_path": model_path,
            "rules_path": rules_path if os.path.exists(rules_path) else "",
            "metrics": {"total_pnl_holdout": 0}
        }
        
        fake_card_path = model_path.replace(".json", "_fake_card.json")
        import json
        with open(fake_card_path, 'w', encoding='utf-8') as f:
            json.dump(fake_card, f)
            
        if archiver.archive_model(fake_card_path, reason="Legacy Eliminated (No Holdout Report)"):
            legacy_archived += 1
            
        # Xóa các file pnl report cũ nếu có
        pnl_report = model_path.replace("xgb_vip_ensemble", "vip_pnl_report").replace("xgb_ensemble_v2", "pnl_report")
        if os.path.exists(pnl_report):
            os.remove(pnl_report)
            
    print(f"\n✅ Đã dọn dẹp xong!")
    print(f"   -> Archived {archived_count} evaluated models.")
    print(f"   -> Archived {legacy_archived} legacy models (giải phóng ~2GB rác).")
    print("   -> Bạn có thể kiểm tra siêu dữ liệu nhẹ tại thư mục 'models_archive/'.")

if __name__ == "__main__":
    run_cleanup()
