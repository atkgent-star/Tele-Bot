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
                
    print(f"✅ Đã dọn dẹp xong. Đã lưu archive cho {archived_count} models.")
    print("   -> Bạn có thể kiểm tra siêu dữ liệu nhẹ tại thư mục 'models_archive/'.")

if __name__ == "__main__":
    run_cleanup()
