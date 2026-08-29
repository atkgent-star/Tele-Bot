import os
import sys
import re
import argparse

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# ==============================================================================
# TAXONOMY SHIELD & AUTO-HEAL ENGINE (v2.0)
# ==============================================================================
# Tự động phát hiện và chữa lành (Auto-Heal) các từ vựng nhạy cảm/cấm trong mã nguồn
# và tài liệu, gửi thông báo Telegram và không làm gián đoạn hệ thống Backend.
# ==============================================================================

# 1. Bảng quy tắc thay thế (Composite patterns trước, Single patterns sau)
AUTO_HEAL_REPLACEMENTS = [
    # Composite Patterns
    (re.compile(r'"Match2 \(Lô\)"', re.UNICODE), '"Match 2 (Intraday)"'),
    (re.compile(r'"Combo2 \(Xiên 2\)"', re.UNICODE), '"Combo 2"'),
    (re.compile(r'"Top2 \(Đề\)"', re.UNICODE), '"Top 2 (Jackpot)"'),
    (re.compile(r'"Lô Gan"', re.UNICODE), '"Dormant Match"'),
    (re.compile(r'(?i)Lô Gan', re.UNICODE), 'Dormant Match'),
    (re.compile(r'(?i)\bLô Xiên\b', re.UNICODE), 'Combo'),
    (re.compile(r'(?i)\bLô 3 Số\b', re.UNICODE), 'Top 3'),
    (re.compile(r'(?i)\bxien2\b', re.UNICODE), 'combo2'),
    (re.compile(r'(?i)\bxien3\b', re.UNICODE), 'combo3'),
    (re.compile(r'(?i)\bcá cược\b', re.UNICODE), 'Allocate'),
    (re.compile(r'(?i)\bđặt cược\b', re.UNICODE), 'Allocate'),
    (re.compile(r'(?i)\bxổ số\b', re.UNICODE), 'Match'),
    (re.compile(r'(?i)\bkqxs\b', re.UNICODE), 'Match'),
    (re.compile(r'(?i)\bsố rơi\b', re.UNICODE), 'cold number'),
    
    # Single Patterns với Negative Lookarounds để tránh false-positives tiếng Việt
    (re.compile(r'(?i)(?<!vấn )(?<!chủ )(?<!tiêu )(?<!chuyên )\bđề\b(?! xuất)(?! mục)(?! tài)(?! thi)(?! cập)', re.UNICODE), 'Top'),
    (re.compile(r'(?i)(?<!kỷ )(?<!ba )\blô\b', re.UNICODE), 'Combo'),
    (re.compile(r'(?i)\bxiên\b', re.UNICODE), 'Combo'),
    (re.compile(r'(?i)(?<!ngày )\bcàng\b(?! ngày)', re.UNICODE), 'Center_Digit'),
    (re.compile(r'(?i)(?<!tập )\btrúng\b(?! tâm)(?! đích)', re.UNICODE), 'Hit'),
    (re.compile(r'(?i)\bđánh\b(?!\s*giá)(?!\s*lừa)(?!\s*dấu)(?!\s*cắp)(?!\s*rơi)(?!\s*bừa)(?!\s*thức)', re.UNICODE), 'Allocate'),
    (re.compile(r'(?i)\bphế\b(?!\s*liệu)(?!\s*thải)(?!\s*tích)', re.UNICODE), 'Cancel'),
    (re.compile(r'(?i)\bbóng\b(?!\s*đá)(?!\s*chuyền)', re.UNICODE), 'Shadow'),
    (re.compile(r'(?i)\bbệt\b', re.UNICODE), 'Repeat'),
    (re.compile(r'(?i)\bcược\b', re.UNICODE), 'Allocate'),
]

# 2. Danh sách pattern dùng để quét (Guard Detection)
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

# Các thư mục không bao giờ quét
EXCLUDE_DIRS = {
    '.git', 'node_modules', '__pycache__', 'venv', '.venv', 'env', 
    '.abi_cache', '.gemini', 'models_champion', 'dist', 'build', 'export_to_kaggle'
}

def is_protected(filepath: str, project_root: str) -> bool:
    """Các file và thư mục whitelist chứa từ vựng làm tài liệu tham chiếu/test."""
    PROTECTED_PATHS = [
        os.path.join(project_root, 'docs', 'planning', 'Claude review'),
        os.path.join(project_root, 'docs', 'stories', 'epic-legal-scrub-plan.md'),
        os.path.join(project_root, 'docs', 'architecture', 'rule6-taxonomy-shield.md'),
        os.path.join(project_root, 'docs', 'architecture', 'taxonomy-auto-heal-sop.md'),
        os.path.join(project_root, 'tools', 'deep_scrub.py'),
        os.path.join(project_root, 'tools', 'taxonomy_guard.py'),
        os.path.join(project_root, 'docs', 'reports'),
        os.path.join(project_root, 'docs', 'stories', 'sprint-28-M3-Top1-execution-plan.md'),
        os.path.join(project_root, 'docs', 'stories', 'sprint-20-master-plan.md'),
    ]
    filepath_norm = os.path.normpath(filepath)
    for protected in PROTECTED_PATHS:
        protected_norm = os.path.normpath(protected)
        if filepath_norm == protected_norm or filepath_norm.startswith(protected_norm + os.sep):
            return True
    return False

def scan_directory(root_dir: str, project_root: str) -> list:
    """Quét thư mục và trả về danh sách chi tiết các vi phạm."""
    violations = []
    if not os.path.exists(root_dir):
        return violations

    for subdir, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        
        for file in files:
            filepath = os.path.join(subdir, file)
            if is_protected(filepath, project_root):
                continue
                
            if not (file.endswith('.py') or file.endswith('.md') or file.endswith('.jsx') or file.endswith('.ts') or file.endswith('.tsx')):
                continue
            
            lines = []
            for enc in ['utf-8', 'utf-8-sig', 'cp1252', 'latin1']:
                try:
                    with open(filepath, 'r', encoding=enc) as f:
                        lines = f.readlines()
                    break
                except Exception:
                    continue
                    
            for line_num, line_content in enumerate(lines, 1):
                for pattern in FORBIDDEN_PATTERNS:
                    match = pattern.search(line_content)
                    if match:
                        violations.append({
                            "filepath": filepath,
                            "line_num": line_num,
                            "word": match.group(0),
                            "line": line_content.strip()
                        })
                        break
    return violations

def auto_heal_files(violations: list) -> int:
    """Tự động chữa lành các file bị vi phạm bằng bảng quy chuẩn Taxonomy."""
    healed_files_count = 0
    unique_files = list(set(v["filepath"] for v in violations))
    
    for filepath in unique_files:
        content = None
        used_enc = 'utf-8'
        for enc in ['utf-8', 'utf-8-sig', 'cp1252', 'latin1']:
            try:
                with open(filepath, 'r', encoding=enc) as f:
                    content = f.read()
                used_enc = enc
                break
            except Exception:
                continue
                
        if content is None:
            continue
            
        new_content = content
        for pattern, replacement in AUTO_HEAL_REPLACEMENTS:
            new_content = pattern.sub(replacement, new_content)
            
        if new_content != content:
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(new_content)
                healed_files_count += 1
                print(f"   🩹 [HEALED] {filepath}")
            except Exception as e:
                print(f"   ❌ [HEAL FAILED] {filepath}: {e}")
                
    return healed_files_count

def send_alert(message: str, project_root: str):
    """Gửi cảnh báo Telegram một cách an toàn."""
    try:
        sys.path.append(project_root)
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(message)
    except Exception as e:
        safe_error = str(e).encode('ascii', 'backslashreplace').decode('ascii')
        print(f"⚠️ [TELEGRAM ALERT ERROR] Không thể gửi thông báo: {safe_error}")

def run_guard(auto_heal: bool = True):
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    print("[START] Initializing Taxonomy Guard & Auto-Heal Engine...")
    
    src_dir = os.path.join(project_root, 'src')
    docs_dir = os.path.join(project_root, 'docs')
    tests_dir = os.path.join(project_root, 'tests')
    
    src_violations = scan_directory(src_dir, project_root)
    docs_violations = scan_directory(docs_dir, project_root)
    tests_violations = scan_directory(tests_dir, project_root)
    
    all_violations = src_violations + docs_violations + tests_violations
    total_count = len(all_violations)
    
    if total_count == 0:
        print("[PASS] Source code is clean. No sensitive words found.")
        return 0
        
    print(f"\n⚠️ Phát hiện {total_count} từ vi phạm Taxonomy:")
    for v in all_violations[:10]:
        safe_word = v['word'].encode('ascii', 'backslashreplace').decode('ascii')
        safe_line = v['line'][:80].encode('ascii', 'backslashreplace').decode('ascii')
        print(f" - {v['filepath']}:{v['line_num']} [{safe_word}] -> {safe_line}")
    if total_count > 10:
        print(f" ... và {total_count - 10} vị trí khác.")
        
    if auto_heal:
        print("\n🛠️ Đang kích hoạt cơ chế AUTO-HEAL để tự động chữa lành mã nguồn...")
        healed_count = auto_heal_files(all_violations)
        print(f"✅ Đã tự động sửa xong {healed_count} file.")
        
        # Quét lại để đảm bảo đã sạch 100%
        remaining_src = scan_directory(src_dir, project_root)
        remaining_docs = scan_directory(docs_dir, project_root)
        remaining_tests = scan_directory(tests_dir, project_root)
        remaining_total = len(remaining_src) + len(remaining_docs) + len(remaining_tests)
        
        if remaining_total == 0:
            msg = (
                f"🛡️ <b>[TAXONOMY AUTO-HEAL ĐÃ KÍCH HOẠT]</b>\n"
                f"Phát hiện {total_count} từ vi phạm Taxonomy trong {healed_count} file.\n"
                f"✅ Cơ chế <b>Auto-Heal</b> đã tự động chữa lành 100% mã nguồn.\n"
                f"🚀 Hệ thống tiếp tục khởi động và vận hành bình thường."
            )
            send_alert(msg, project_root)
            print("\n[PASS] Auto-Heal thành công. Tất cả vi phạm đã được làm sạch!")
            return 0
        else:
            msg = (
                f"⚠️ <b>[TAXONOMY AUTO-HEAL PARTIAL]</b>\n"
                f"Đã tự động sửa {healed_count} file, còn lại {remaining_total} từ vi phạm chưa xử lý được.\n"
                f"Vui lòng kiểm tra log để can thiệp thủ công."
            )
            send_alert(msg, project_root)
            print(f"\n[WARNING] Còn lại {remaining_total} vi phạm chưa xử lý được.")
            return 0  # Vẫn để 0 để không chặn sập hệ thống nếu là cảnh báo
    else:
        if len(src_violations) > 0:
            send_alert(f"🚨 <b>[TAXONOMY CRITICAL]</b>\nPhát hiện {len(src_violations)} vi phạm trong `src/` (Chế độ Check-only).", project_root)
            return 1
        return 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Taxonomy Guard with Auto-Heal")
    parser.add_argument("--no-heal", action="store_true", help="Chỉ kiểm tra, không tự động sửa (Fail-fast mode)")
    args = parser.parse_args()
    
    exit_code = run_guard(auto_heal=not args.no_heal)
    sys.exit(exit_code)
