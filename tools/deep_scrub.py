import os
import re
import argparse
import shutil
import datetime
import subprocess

project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# Mapping for string replacements with strict lookarounds to avoid Vietnamese false positives
REPLACEMENTS = [
    # ⬆️ COMPOSITE PATTERNS FIRST (trước khi các từ đơn bị thay)
    (re.compile(r'"Match2 \(Lô\)"', re.UNICODE), '"Match 2 (Intraday)"'),
    (re.compile(r'"Combo2 \(Xiên 2\)"', re.UNICODE), '"Combo 2"'),
    (re.compile(r'"Top2 \(Đề\)"', re.UNICODE), '"Top 2 (Jackpot)"'),
    (re.compile(r'"Lô Gan"', re.UNICODE), '"Dormant Match"'),
    (re.compile(r'(?i)Lô Gan', re.UNICODE), 'Dormant Match'),
    (re.compile(r'(?i)\bLô Xiên\b', re.UNICODE), 'Combo'),
    (re.compile(r'(?i)\bLô 3 Số\b', re.UNICODE), 'Top 3'),
    (re.compile(r'(?i)\bxien2\b', re.UNICODE), 'combo2'),
    (re.compile(r'(?i)\bxien3\b', re.UNICODE), 'combo3'),
    (re.compile(r'(?i)\bcá cược\b', re.UNICODE), 'betting position'),
    (re.compile(r'(?i)\bđặt cược\b', re.UNICODE), 'allocate position'),
    (re.compile(r'(?i)\bxổ số\b', re.UNICODE), 'lottery draw'),
    (re.compile(r'(?i)\bsố rơi\b', re.UNICODE), 'cold number'),
    
    # ML Config Keys (for variable names, just to be safe if they exist)
    (re.compile(r'\blo_cost\b'), 'match2_cost'),
    (re.compile(r'\bde_cost\b'), 'top2_cost'),
    (re.compile(r'\bxien_cost\b'), 'combo_cost'),
    (re.compile(r'\blo_payout\b'), 'match2_payout'),
    (re.compile(r'\bde_payout\b'), 'top2_payout'),
    (re.compile(r'\bxien_payout\b'), 'combo_payout'),
    (re.compile(r'\bde3_cost\b'), 'top3_cost'),
    (re.compile(r'\bde3_payout\b'), 'top3_payout'),
    (re.compile(r'\blo_gan\b'), 'dormant_match'),
    
    # Script paths inside the code
    (re.compile(r'trainer_xien'), 'trainer_combo_legacy'),
    (re.compile(r'trainer_l3_cang'), 'trainer_center_digit'),
    (re.compile(r'trainer_3_cang'), 'trainer_top3_legacy'),
    
    # ⬇️ SIMPLE PATTERNS AFTER (sau khi composite đã được xử lý)
    (re.compile(r'(?i)(?<!vấn )(?<!chủ )(?<!tiêu )(?<!chuyên )\bĐề\b(?! xuất)(?! mục)(?! tài)(?! thi)(?! cập)', re.UNICODE), 'Top 2'),
    (re.compile(r'(?i)\bXiên\b', re.UNICODE), 'Combo'),
    (re.compile(r'(?i)(?<!kỷ )(?<!ba )\bLô\b', re.UNICODE), 'Match'),
    (re.compile(r'(?i)(?<!ngày )\bCàng\b(?! ngày)', re.UNICODE), 'Center Digit'),
    (re.compile(r'(?i)(?<!tập )\bTrúng\b(?! tâm)(?! đích)', re.UNICODE), 'Hit'),
    (re.compile(r'(?i)\bĐánh\b(?!\s*giá)(?!\s*lừa)(?!\s*dấu)(?!\s*cắp)(?!\s*rơi)(?!\s*bừa)(?!\s*thức)', re.UNICODE), 'Allocate'),
    (re.compile(r'(?i)\bphế\b(?!\s*liệu)(?!\s*thải)(?!\s*tích)', re.UNICODE), 'fee'),
    (re.compile(r'(?i)\bbóng\b(?!\s*đá)(?!\s*chuyền)', re.UNICODE), 'shadow'),
    (re.compile(r'(?i)\bbệt\b', re.UNICODE), 'repeat'),
    (re.compile(r'(?i)\bcược\b', re.UNICODE), 'position'),
    (re.compile(r'(?i)\bkqxs\b', re.UNICODE), 'draw_result'),
    (re.compile(r'(?i)\bnháy\b(?=\s*(lô|Match))', re.UNICODE), 'match_hit'),
]

RENAME_MAP = {
    'trainer_xien.py': 'trainer_combo_legacy.py',
    'trainer_l3_cang.py': 'trainer_center_digit.py',
    'trainer_3_cang.py': 'trainer_top3_legacy.py'
}

SCAN_SCOPES = [
    (os.path.join(project_root, 'src'), ['.py', '.json']),
    (os.path.join(project_root, 'docs'), ['.md'])
]

# --- Danh sách file được BẢO VỆ TUYỆT ĐỐI ---
# Đây là các file tài liệu kỹ thuật dùng từ nhạy cảm CỐ TÌNH để làm ví dụ/hướng dẫn.
# Nếu scrub sẽ phá hủy ý nghĩa của tài liệu.
PROTECTED_PATHS = [
    os.path.join(project_root, 'docs', 'planning', 'Claude review'),  # Toàn bộ thư mục review của Claude
    os.path.join(project_root, 'docs', 'stories', 'epic-legal-scrub-plan.md'),  # Plan chứa từ nhạy cảm làm spec
    os.path.join(project_root, 'docs', 'architecture', 'rule6-taxonomy-shield.md'),  # Rule doc — dùng từ cấm làm ref
    os.path.join(project_root, 'tools', 'deep_scrub.py'),  # Script này — tự bảo vệ chính nó
    os.path.join(project_root, 'tools', 'taxonomy_guard.py'),  # Guard — chứa regex pattern từ nhạy cảm
]

def is_protected(filepath: str) -> bool:
    """Kiểm tra xem file có thuộc vùng bảo vệ không (Protected whitelist)."""
    filepath_norm = os.path.normpath(filepath)
    for protected in PROTECTED_PATHS:
        protected_norm = os.path.normpath(protected)
        # Kiểm tra nếu là thư mục bảo vệ (prefix match) hoặc file cụ thể
        if filepath_norm == protected_norm or filepath_norm.startswith(protected_norm + os.sep):
            return True
    return False

def backup_file(filepath):
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_path = filepath + f'.bak_{ts}'
    shutil.copy2(filepath, backup_path)
    return backup_path

def process_file(filepath, dry_run=False):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception:
        return 0, 0
        
    new_content = content
    total_subs = 0
    for pattern, replacement in REPLACEMENTS:
        new_content, count = pattern.subn(replacement, new_content)
        total_subs += count
        
    if total_subs > 0:
        if dry_run:
            print(f"[DRY-RUN] Thay đổi {total_subs} chỗ trong: {filepath}")
        else:
            backup_file(filepath)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"✅ Đã scrub ({total_subs} chỗ) file: {filepath}")
        return 1, total_subs
    return 0, 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true', help='Preview thay đổi, không ghi file')
    args = parser.parse_args()

    trainers_dir = os.path.join(project_root, 'src', 'strategy', 'trainers')
    total_files_modified = 0
    total_replacements = 0
    
    # 1. Create renamed files
    for old_name, new_name in RENAME_MAP.items():
        old_path = os.path.join(trainers_dir, old_name)
        new_path = os.path.join(trainers_dir, new_name)
        if os.path.exists(old_path):
            if args.dry_run:
                print(f"[DRY-RUN] Sẽ đổi tên {old_name} -> {new_name} và xóa ruột file cũ.")
            else:
                with open(old_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                with open(new_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                
                with open(old_path, 'w', encoding='utf-8') as f:
                    f.write("# Tệp này đã được thay thế (Legacy). Để đảm bảo an toàn Taxonomy, nội dung đã bị làm rỗng.\n")
                print(f"🔄 Đã chuyển {old_name} -> {new_name}")

    # 2. Scrub everything in specified scopes
    total_protected_skipped = 0
    for scope_dir, ext_list in SCAN_SCOPES:
        for subdir, dirs, files in os.walk(scope_dir):
            dirs[:] = [d for d in dirs if d not in {'.git', '__pycache__', 'node_modules', 'venv', 'env', '.abi_cache'}]
            for file in files:
                if any(file.endswith(ext) for ext in ext_list):
                    if file in RENAME_MAP:
                        continue
                    
                    filepath = os.path.join(subdir, file)
                    
                    # Kiểm tra whitelist bảo vệ trước khi xử lý
                    if is_protected(filepath):
                        if args.dry_run:
                            print(f"[PROTECTED] Bỏ qua (nằm trong vùng bảo vệ): {filepath}")
                        total_protected_skipped += 1
                        continue
                    
                    f_mod, r_mod = process_file(filepath, dry_run=args.dry_run)
                    total_files_modified += f_mod
                    total_replacements += r_mod

    print("-" * 40)
    print("🚀 DEEP SCRUB TỔNG KẺT:")
    print(f"  - Mode: {'DRY-RUN' if args.dry_run else 'WRITE'}")
    print(f"  - Tổng số file thay đổi: {total_files_modified}")
    print(f"  - Tổng số từ khóa bị thay thế: {total_replacements}")
    print(f"  - Tổng số file được bảo vệ (bỏ qua): {total_protected_skipped}")
    
    if not args.dry_run:
        print("\n🔍 Đang gọi taxonomy_guard.py để verify...")
        guard_path = os.path.join(project_root, 'tools', 'taxonomy_guard.py')
        python_exe = os.path.join(project_root, '.venv', 'Scripts', 'python.exe')
        if not os.path.exists(python_exe):
            python_exe = 'python'  # fallback nếu không có venv
        if os.path.exists(guard_path):
            result = subprocess.run([python_exe, guard_path], capture_output=True, text=True)
            print(result.stdout)
            if result.returncode == 0:
                print("✅ CHÚC MẪNG! Không còn violation nào.")
            else:
                print("❌ Vẫn còn violation. Hãy kiểm tra lại.")

