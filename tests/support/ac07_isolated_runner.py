# -*- coding: utf-8 -*-
"""
tests/support/ac07_isolated_runner.py — AC-07 Test Isolation Harness & Phase Runner
===================================================================================
Bảo đảm tính cô lập tuyệt đối (Zero-Touch Production):
1. S01: DB path isolation guard (CẤM ghi vào dinhso.db thật hoặc workspace DB).
2. S02: Directory namespace isolation (Temp staging & champion dirs độc lập).
3. S03: Lock file namespace isolation (Tránh dùng cache/promotion.lock thật).
4. S04: Protected candidate hash guard (Bảo vệ các baseline champion như MB_m3_combo2_win_0_0037).
"""

import os
import sys
import argparse
import tempfile
import shutil
import subprocess
from pathlib import Path

# Safe UTF-8 Handling on Windows console
os.environ["PYTHONIOENCODING"] = "utf-8"
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Danh sách các champion nhạy cảm không được phép ghi đè hay xóa trong tests
PROTECTED_BASELINE_CHAMPIONS = {
    "MB_m3_combo2_win_0_0037_m3_combo2",
    "MB_m1_match2_win",
    "MB_m2_match2_win",
}

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
REAL_DB_PATH = WORKSPACE_ROOT / "dinhso.db"


def assert_isolated_environment(db_path: str, staging_dir: str, champion_dir: str, lock_file: str):
    """
    S01 & S02 & S03 Guards: Xác minh môi trường chạy test là cô lập 100%.
    Fail-closed nếu phát hiện trỏ vào tài nguyên production.
    """
    db_p = Path(db_path).resolve()
    real_db_p = REAL_DB_PATH.resolve()

    if db_p == real_db_p or "dinhso.db" in db_p.name and db_p.parent == WORKSPACE_ROOT:
        raise RuntimeError(
            f"🚨 [S01 VIOLATION] DB path '{db_path}' trỏ vào production database! "
            f"Bắt buộc dùng temp database độc lập."
        )

    stg_p = Path(staging_dir).resolve()
    chm_p = Path(champion_dir).resolve()
    real_stg = (WORKSPACE_ROOT / "models_staging").resolve()
    real_chm = (WORKSPACE_ROOT / "models_champion").resolve()

    if stg_p == real_stg or chm_p == real_chm:
        raise RuntimeError(
            f"🚨 [S02 VIOLATION] Thư mục staging ({staging_dir}) hoặc champion ({champion_dir}) "
            f"trỏ vào thư mục production! Bắt buộc dùng isolated temp directories."
        )

    lck_p = Path(lock_file).resolve()
    real_lck = (WORKSPACE_ROOT / "cache" / "promotion.lock").resolve()
    if lck_p == real_lck:
        raise RuntimeError(
            f"🚨 [S03 VIOLATION] Lock file '{lock_file}' trỏ vào production lock! "
            f"Bắt buộc dùng isolated temp lock file."
        )


import hashlib

BASELINE_CHAMPION_HASHES = {}
REAL_DB_INITIAL_HASH = None
INITIAL_CHAMPION_FILES = set()


def snapshot_protected_champions_hashes():
    """
    Chụp ảnh băm SHA-256 ban đầu của dinhso.db và TOÀN BỘ file trong models_champion/
    trước khi chạy bất kỳ test nào.
    """
    global BASELINE_CHAMPION_HASHES, REAL_DB_INITIAL_HASH, INITIAL_CHAMPION_FILES
    BASELINE_CHAMPION_HASHES = {}
    INITIAL_CHAMPION_FILES = set()
    REAL_DB_INITIAL_HASH = None

    # 1. Chụp hash dinhso.db thật nếu tồn tại
    if REAL_DB_PATH.exists():
        try:
            with open(REAL_DB_PATH, "rb") as f:
                REAL_DB_INITIAL_HASH = hashlib.sha256(f.read()).hexdigest()
        except Exception as e:
            print(f"⚠️ Không thể đọc hash dinhso.db ban đầu: {e}")

    # 2. Chụp hash của TOÀN BỘ files trong models_champion
    real_chm = WORKSPACE_ROOT / "models_champion"
    if real_chm.exists():
        for item in real_chm.rglob("*"):
            if item.is_file():
                rel_path = str(item.relative_to(real_chm))
                INITIAL_CHAMPION_FILES.add(rel_path)
                try:
                    with open(item, "rb") as f:
                        BASELINE_CHAMPION_HASHES[str(item.resolve())] = hashlib.sha256(f.read()).hexdigest()
                except Exception as e:
                    print(f"⚠️ Không thể đọc hash cho {item}: {e}")


def assert_protected_champions_intact():
    """
    S04 Guard: Đảm bảo dinhso.db và toàn bộ artifact champion trong workspace không bị can thiệp.
    So sánh SHA-256 pre-test và post-test để chứng minh tính bất biến 100%.
    """
    global INITIAL_CHAMPION_FILES
    if not INITIAL_CHAMPION_FILES:
        snapshot_protected_champions_hashes()
        return

    # 1. Kiểm tra tuyệt đối dinhso.db không bị thay đổi
    if REAL_DB_INITIAL_HASH and REAL_DB_PATH.exists():
        with open(REAL_DB_PATH, "rb") as f:
            cur_db_hash = hashlib.sha256(f.read()).hexdigest()
        if cur_db_hash != REAL_DB_INITIAL_HASH:
            raise RuntimeError(
                f"🚨 [S01 CRITICAL VIOLATION] File dinhso.db sản xuất đã bị ghi đè/thay đổi! "
                f"Pre-hash: {REAL_DB_INITIAL_HASH}, Post-hash: {cur_db_hash}"
            )

    real_chm = WORKSPACE_ROOT / "models_champion"
    if not real_chm.exists():
        return

    # 2. Kiểm tra không có file mới nào bị xả rác vào models_champion
    current_files = {str(item.relative_to(real_chm)) for item in real_chm.rglob("*") if item.is_file()}
    new_files = current_files - INITIAL_CHAMPION_FILES
    if new_files:
        raise RuntimeError(
            f"🚨 [S02 CRITICAL VIOLATION] Phát hiện files mới bị ghi vào models_champion sản xuất! "
            f"Files: {new_files}"
        )

    # 3. Kiểm tra đối chiếu hash từng file với snapshot ban đầu
    if BASELINE_CHAMPION_HASHES:
        for path_str, expected_hash in BASELINE_CHAMPION_HASHES.items():
            p = Path(path_str)
            if not p.exists():
                raise RuntimeError(f"🚨 [S04 VIOLATION] Champion file bị xóa khỏi models_champion: {p}")
            with open(p, "rb") as f:
                cur_hash = hashlib.sha256(f.read()).hexdigest()
            if cur_hash != expected_hash:
                raise RuntimeError(
                    f"🚨 [S04 VIOLATION] Protected champion file bị can thiệp nội dung! "
                    f"File: {p}, Pre-hash: {expected_hash}, Post-hash: {cur_hash}"
                )

    # 4. Kiểm tra không file nào bị rỗng
    for base_id in PROTECTED_BASELINE_CHAMPIONS:
        thr_matches = list(real_chm.glob(f"*{base_id}*_threshold.json"))
        for m in thr_matches:
            if m.stat().st_size == 0:
                raise RuntimeError(f"🚨 [S04 VIOLATION] Protected champion file bị rỗng: {m}")


def run_pytest_phase(phase_name: str, test_paths: list, extra_env: dict = None) -> int:
    """
    Chạy pytest cho một phase cụ thể với môi trường cô lập hoàn toàn.
    """
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)

    # Đảm bảo pythonpath có workspace root
    env["PYTHONPATH"] = str(WORKSPACE_ROOT) + (os.pathsep + env["PYTHONPATH"] if "PYTHONPATH" in env else "")

    cmd = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-v",
        "--tb=short",
    ] + test_paths

    print(f"\n======================================================================")
    print(f"🚀 [AC-07 RUNNER] Chạy Phase: {phase_name.upper()}")
    print(f"   Command: {' '.join(cmd)}")
    print(f"======================================================================")

    res = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT), env=env)
    return res.returncode


def main():
    parser = argparse.ArgumentParser(description="AC-07 Isolated Test Runner")
    parser.add_argument(
        "--phase",
        choices=["safety", "collect", "schema", "protocol", "serving", "e2e", "all"],
        default="all",
        help="Phase to execute (default: all)",
    )
    args = parser.parse_args()

    # Pre-flight check protected champions (Chụp SHA-256 snapshot trước khi chạy test)
    snapshot_protected_champions_hashes()
    assert_protected_champions_intact()

    # Tạo môi trường temp cô lập cho runner
    tmp_root = tempfile.mkdtemp(prefix="ac07_harness_")
    tmp_db = os.path.join(tmp_root, "isolated_test.db")
    tmp_stg = os.path.join(tmp_root, "staging")
    tmp_chm = os.path.join(tmp_root, "champion")
    tmp_lck = os.path.join(tmp_root, "test_promotion.lock")
    tmp_cfg = os.path.join(tmp_root, "trade_champions.json")

    os.makedirs(tmp_stg, exist_ok=True)
    os.makedirs(tmp_chm, exist_ok=True)

    with open(tmp_cfg, "w", encoding="utf-8") as f:
        f.write('{"quarantined": []}')

    tmp_receipts = os.path.join(tmp_root, "receipts")
    os.makedirs(tmp_receipts, exist_ok=True)

    # Kiểm tra S01-S03 guards
    assert_isolated_environment(tmp_db, tmp_stg, tmp_chm, tmp_lck)

    isolated_env = {
        "DINHSO_DB_PATH": tmp_db,
        "DATABASE_URL": f"sqlite:///{tmp_db}",
        "MODELS_STAGING_DIR": tmp_stg,
        "MODELS_CHAMPION_DIR": tmp_chm,
        "PROMOTION_LOCK_FILE": tmp_lck,
        "TRADE_CHAMPIONS_CONFIG": tmp_cfg,
        "INFERENCE_RECEIPT_DIR": tmp_receipts,
        "INFERENCE_SERVER_PORT": "17999",
        "AC07_ISOLATED_TEST": "1",
    }

    phase_map = {
        "safety": ["tests/ac07/test_w0_safety_invariants.py"],
        "collect": ["tests/ac07/test_w0_safety_invariants.py", "tests/ac07/test_w1_schema_repository.py"],
        "schema": ["tests/ac07/test_w1_schema_repository.py"],
        "protocol": ["tests/ac07/test_w2_canonical_signals.py", "tests/ac07/test_w3_promotion_protocol.py"],
        "serving": ["tests/ac07/test_w4_serving_and_telegram.py"],
        "e2e": ["tests/ac07/test_w5_e2e_closure.py"],
    }

    try:
        if args.phase == "all":
            phases_to_run = ["safety", "schema", "protocol", "serving", "e2e"]
        else:
            phases_to_run = [args.phase]

        for ph in phases_to_run:
            targets = phase_map.get(ph, [])
            # Lọc các file tồn tại
            existing_targets = [t for t in targets if (WORKSPACE_ROOT / t).exists()]
            if not existing_targets:
                print(f"⚠️ Phase '{ph}' chưa có test files để chạy ({targets}).")
                continue

            code = run_pytest_phase(ph, existing_targets, extra_env=isolated_env)
            if code != 0:
                print(f"❌ Phase '{ph}' FAILED với exit code {code}.")
                sys.exit(code)
            else:
                assert_protected_champions_intact()
                print(f"✅ Phase '{ph}' PASSED exit 0 (Production assets verified intact).")

        # Post-flight check protected champions
        assert_protected_champions_intact()
        print("\n🎉 [AC-07 RUNNER] Toàn bộ phase yêu cầu đã hoàn tất thành công (exit 0)!")
        sys.exit(0)

    finally:
        try:
            shutil.rmtree(tmp_root, ignore_errors=True)
        except Exception:
            pass


if __name__ == "__main__":
    main()
