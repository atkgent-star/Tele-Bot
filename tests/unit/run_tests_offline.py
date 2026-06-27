import sys
import os
import io

# Ép stdout/stderr xuất ra UTF-8 để hiển thị trên Windows PowerShell không bị lỗi encoding
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# Thêm đường dẫn root dự án vào sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from tests.unit.test_metaphysics_offline import (
    test_bazi_time_engine_dict_input,
    test_bazi_time_engine_chinese_string_input,
    test_bazi_time_engine_empty_input,
    test_qimen_time_engine_vietnamese_input,
    test_qimen_time_engine_chinese_input,
    test_qimen_time_engine_empty_input
)
from tests.unit.test_batch_calculator import test_typescript_batch_calculator

if __name__ == "__main__":
    tests = [
        ("test_bazi_time_engine_dict_input", test_bazi_time_engine_dict_input),
        ("test_bazi_time_engine_chinese_string_input", test_bazi_time_engine_chinese_string_input),
        ("test_bazi_time_engine_empty_input", test_bazi_time_engine_empty_input),
        ("test_qimen_time_engine_vietnamese_input", test_qimen_time_engine_vietnamese_input),
        ("test_qimen_time_engine_chinese_input", test_qimen_time_engine_chinese_input),
        ("test_qimen_time_engine_empty_input", test_qimen_time_engine_empty_input),
        ("test_typescript_batch_calculator", test_typescript_batch_calculator)
    ]
    
    passed = 0
    failed = 0
    print("=" * 60)
    print("RUNNING METAPHYSICAL OFFLINE ENGINE TESTS...")
    print("=" * 60)
    
    for name, func in tests:
        try:
            func()
            print(f"PASSED - {name}")
            passed += 1
        except Exception as e:
            print(f"FAILED - {name}: {e}")
            failed += 1
            
    print("=" * 60)
    print(f"SUMMARY: Passed {passed}/{len(tests)}, Failed {failed}")
    print("=" * 60)
    
    if failed > 0:
        sys.exit(1)
    else:
        sys.exit(0)
