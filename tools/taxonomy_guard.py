import os
import sys
import re

FORBIDDEN_PATTERNS = [
    re.compile(r'(?i)(?<!vấn )(?<!chủ )(?<!tiêu )(?<!chuyên )\bđề\b(?! xuất)(?! mục)(?! tài)(?! thi)(?! cập)', re.UNICODE),
    re.compile(r'(?i)(?<!kỷ )(?<!ba )\blô\b', re.UNICODE),
    re.compile(r'(?i)\bxiên\b', re.UNICODE),
    re.compile(r'(?i)(?<!ngày )\bcàng\b(?! ngày)', re.UNICODE),
    re.compile(r'(?i)(?<!tập )\btrúng\b(?! tâm)(?! đích)', re.UNICODE),
    re.compile(r'(?i)\bđánh\b(?!\s*giá)(?!\s*lừa)(?!\s*dấu)(?!\s*cắp)(?!\s*rơi)(?!\s*bừa)(?!\s*thức)', re.UNICODE),
    re.compile(r'(?i)\bphế\b(?!\s*liệu)(?!\s*thải)(?!\s*tích)', re.UNICODE),
    re.compile(r'(?i)\bbóng\b(?!\s*đá)(?!\s*chuyền)', re.UNICODE),
    re.compile(r'(?i)\bbệt\b', re.UNICODE),
    re.compile(r'(?i)\bcá cược\b', re.UNICODE),
    re.compile(r'(?i)\bđặt cược\b', re.UNICODE),
    re.compile(r'(?i)\bcược\b', re.UNICODE),
    re.compile(r'(?i)\bxổ số\b', re.UNICODE),
    re.compile(r'(?i)\bkqxs\b', re.UNICODE),
]

# Các thư mục không bao giờ quét (tên thư mục gốc/nhỏ)
EXCLUDE_DIRS = {
    '.git', 'node_modules', '__pycache__', 'venv', 'env', 
    '.abi_cache', '.gemini', 'models_champion', 'frontend_app', 'docs'
}

def is_protected(filepath: str, project_root: str) -> bool:
    """Giống hệt hàm is_protected của deep_scrub.py"""
    PROTECTED_PATHS = [
        os.path.join(project_root, 'docs', 'planning', 'Claude review'),
        os.path.join(project_root, 'docs', 'stories', 'epic-legal-scrub-plan.md'),
        os.path.join(project_root, 'docs', 'architecture', 'rule6-taxonomy-shield.md'),
        os.path.join(project_root, 'tools', 'deep_scrub.py'),
        os.path.join(project_root, 'tools', 'taxonomy_guard.py'),
        os.path.join(project_root, 'docs', 'reports'),  # Bỏ qua report cũ
        os.path.join(project_root, 'docs', 'stories', 'sprint-28-M3-Top1-execution-plan.md'),
        os.path.join(project_root, 'docs', 'stories', 'sprint-20-master-plan.md'),
    ]
    
    filepath_norm = os.path.normpath(filepath)
    for protected in PROTECTED_PATHS:
        protected_norm = os.path.normpath(protected)
        if filepath_norm == protected_norm or filepath_norm.startswith(protected_norm + os.sep):
            return True
    return False

def scan_directory(root_dir: str, project_root: str) -> int:
    """Quét toàn bộ file trong thư mục để tìm từ cấm"""
    violations = 0
    
    for subdir, dirs, files in os.walk(root_dir):
        # Lọc bỏ thư mục không cần quét
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        
        for file in files:
            filepath = os.path.join(subdir, file)
            
            if is_protected(filepath, project_root):
                continue
                
            # Chỉ quét file Python và Markdown
            if not (file.endswith('.py') or file.endswith('.md') or file.endswith('.jsx') or file.endswith('.ts') or file.endswith('.tsx')):
                continue
            
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                    
                for line_num, line_content in enumerate(lines, 1):
                    for pattern in FORBIDDEN_PATTERNS:
                        match = pattern.search(line_content)
                        if match:
                            word = match.group(0)
                            
                            print(f"🚨 [TAXONOMY VIOLATION] {filepath}:{line_num}")
                            print(f"   Lỗi chứa từ cấm: '{word}'")
                            print(f"   Code: {line_content.strip()}")
                            print("-" * 50)
                            violations += 1
                            break # Chuyển sang dòng tiếp theo nếu đã dính lỗi
            except UnicodeDecodeError:
                # Bỏ qua các file binary hoặc lỗi encoding
                pass
                
    return violations

if __name__ == "__main__":
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    print("🛡️ Khởi động Taxonomy Guard (Legal Scrub)...")
    
    # Quét src và docs
    src_violations = scan_directory(os.path.join(project_root, 'src'), project_root)
    docs_violations = scan_directory(os.path.join(project_root, 'docs'), project_root)
    
    total_violations = src_violations + docs_violations
    
    if src_violations > 0:
        print(f"❌ NGHIÊM TRỌNG: Phát hiện {src_violations} vi phạm ngôn từ pháp lý (Taxonomy) trong SRC!")
        print("Vui lòng thay thế bằng: Match, Top, Combo, Center_Digit, Allocate, Hit.")
        sys.exit(1)
    elif docs_violations > 0:
        print(f"⚠️ CẢNH BÁO: Phát hiện {docs_violations} vi phạm ngôn từ pháp lý trong thư mục DOCS!")
        print("Vui lòng thay thế bằng: Match, Top, Combo, Center_Digit, Allocate, Hit.")
        print("=> Hệ thống vẫn tiếp tục chạy. Đang gửi Telegram cảnh báo...")
        
        try:
            sys.path.append(project_root)
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(f"⚠️ <b>[TAXONOMY WARNING]</b>\nPhát hiện {docs_violations} vi phạm từ ngữ cấm trong tài liệu (`docs/`). Vui lòng kiểm tra và sửa lại, hệ thống vẫn tiếp tục hoạt động.")
        except Exception as e:
            print(f"Không thể gửi thông báo Telegram: {e}")
            
        sys.exit(0) # Bỏ qua lỗi Docs để hệ thống không bị sập
    else:
        print("✅ [PASS] Mã nguồn an toàn. Không phát hiện ngôn từ nhạy cảm.")
        sys.exit(0)
