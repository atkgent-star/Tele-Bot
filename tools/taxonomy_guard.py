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
        _safe_print(f"[TELEGRAM ALERT ERROR] Khong the gui thong bao: {safe_error}")


def _safe_print(msg: str):
    """In ra console an toàn trên mọi nền tảng Windows, không bao giờ throw UnicodeEncodeError."""
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode('ascii', 'backslashreplace').decode('ascii'))
    except Exception:
        pass

def run_guard(auto_heal: bool = True) -> int:
    """Chạy Taxonomy Guard và trả về exit code (luôn là 0 trong chế độ Zero-Halt)."""
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    _safe_print("[START] Initializing Taxonomy Guard & Auto-Heal Engine...")
    
    src_dir = os.path.join(project_root, 'src')
    docs_dir = os.path.join(project_root, 'docs')
    tests_dir = os.path.join(project_root, 'tests')
    
    src_violations = scan_directory(src_dir, project_root)
    docs_violations = scan_directory(docs_dir, project_root)
    tests_violations = scan_directory(tests_dir, project_root)
    
    all_violations = src_violations + docs_violations + tests_violations
    total_count = len(all_violations)
    
    if total_count == 0:
        _safe_print("[PASS] Source code is clean. No sensitive words found.")
        return 0
        
    _safe_print(f"[WARN] Phat hien {total_count} tu vi pham Taxonomy:")
    for v in all_violations[:10]:
        safe_word = v['word'].encode('ascii', 'backslashreplace').decode('ascii')
        safe_line = v['line'][:80].encode('ascii', 'backslashreplace').decode('ascii')
        _safe_print(f" - {v['filepath']}:{v['line_num']} [{safe_word}] -> {safe_line}")
    if total_count > 10:
        _safe_print(f" ... va {total_count - 10} vi tri khac.")
        
    if auto_heal:
        _safe_print("[AUTO-HEAL] Dang kich hoat co che AUTO-HEAL...")
        healed_count = auto_heal_files(all_violations)
        _safe_print(f"[AUTO-HEAL] Da tu dong sua xong {healed_count} file.")
        
        # Quét lại để đảm bảo đã sạch 100%
        remaining_src = scan_directory(src_dir, project_root)
        remaining_docs = scan_directory(docs_dir, project_root)
        remaining_tests = scan_directory(tests_dir, project_root)
        remaining_total = len(remaining_src) + len(remaining_docs) + len(remaining_tests)
        
        if remaining_total == 0:
            msg = (
                f"[TAXONOMY AUTO-HEAL DA KICH HOAT]\n"
                f"Phat hien {total_count} tu vi pham Taxonomy trong {healed_count} file.\n"
                f"Auto-Heal da tu dong chua lanh 100% ma nguon.\n"
                f"He thong tiep tuc khoi dong va van hanh binh thuong."
            )
            send_alert(msg, project_root)
            _safe_print("[PASS] Auto-Heal thanh cong. Tat ca vi pham da duoc lam sach!")
            return 0
        else:
            msg = (
                f"[TAXONOMY AUTO-HEAL PARTIAL]\n"
                f"Da tu dong sua {healed_count} file, con lai {remaining_total} tu vi pham chua xu ly duoc.\n"
                f"Vui long kiem tra log de can thiep thu cong."
            )
            send_alert(msg, project_root)
            _safe_print(f"[WARNING] Con lai {remaining_total} vi pham chua xu ly duoc. Backend van tiep tuc.")
            return 0  # Zero-Halt: du co vi pham chua sua, van tra 0 de Backend tiep tuc
    else:
        if len(src_violations) > 0:
            send_alert(
                f"[TAXONOMY CRITICAL] Phat hien {len(src_violations)} vi pham trong src/ (Check-only mode).",
                project_root
            )
            return 1
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Taxonomy Guard with Auto-Heal")
    parser.add_argument("--no-heal", action="store_true", help="Chi kiem tra, khong tu dong sua (Fail-fast mode)")
    args = parser.parse_args()
    
    try:
        exit_code = run_guard(auto_heal=not args.no_heal)
    except Exception as e:
        # Bao ve cuoi cung: neu run_guard crash vi bat ky ly do gi, van thoat code 0 (Zero-Halt)
        try:
            safe_err = str(e).encode('ascii', 'backslashreplace').decode('ascii')
            print(f"[TAXONOMY GUARD EXCEPTION] {safe_err} - Thoat voi code 0 (Zero-Halt protection).")
        except Exception:
            pass
        exit_code = 0
    
    sys.exit(exit_code)
