import os
import json
import sqlite3
import sys

# Đảm bảo đường dẫn đúng
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config.m8_constants import M8_LEADERBOARD_PATH, M8_MIN_CHAMPIONS, M8_DB_TABLE

def run_preflight_checks():
    print("="*50)
    print("🚀 M8 PRE-FLIGHT CHECKLIST")
    print("="*50)
    
    passed = True
    
    # 1. Kiểm tra Leaderboard JSON
    print(f"1. Kiểm tra {M8_LEADERBOARD_PATH}...", end=" ")
    if not os.path.exists(M8_LEADERBOARD_PATH):
        print("❌ FAILED (Không tìm thấy file)")
        passed = False
    else:
        try:
            with open(M8_LEADERBOARD_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                
            if "champions" not in data:
                print("❌ FAILED (Thiếu key 'champions')")
                passed = False
            else:
                m2_count = sum(1 for c in data["champions"] if c.get("stream_type") == "match2")
                t2_count = sum(1 for c in data["champions"] if c.get("stream_type") == "top2")
                
                if m2_count < M8_MIN_CHAMPIONS or t2_count < M8_MIN_CHAMPIONS:
                    print(f"❌ FAILED (Không đủ {M8_MIN_CHAMPIONS} champions mỗi luồng. M2: {m2_count}, T2: {t2_count})")
                    passed = False
                else:
                    print(f"✅ PASSED (M2: {m2_count}, T2: {t2_count})")
        except Exception as e:
            print(f"❌ FAILED (Lỗi đọc JSON: {e})")
            passed = False
            
    # 2. Kiểm tra Database Schema
    print(f"2. Kiểm tra cột 'tag' trong bảng {M8_DB_TABLE}...", end=" ")
    try:
        conn = sqlite3.connect("dinhso.db")
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({M8_DB_TABLE});")
        columns = [row[1] for row in cursor.fetchall()]
        
        if "tag" not in columns:
            print(f"❌ FAILED (Bảng {M8_DB_TABLE} thiếu cột 'tag')")
            passed = False
        else:
            print("✅ PASSED")
            
        conn.close()
    except Exception as e:
        print(f"❌ FAILED (Lỗi truy xuất DB: {e})")
        passed = False
        
    print("="*50)
    if passed:
        print("🎉 TẤT CẢ ĐIỀU KIỆN ĐÃ SẴN SÀNG ĐỂ CHẠY M8!")
        sys.exit(0)
    else:
        print("🚨 PRE-FLIGHT THẤT BẠI. Vui lòng kiểm tra lại cấu hình!")
        sys.exit(1)

if __name__ == "__main__":
    run_preflight_checks()
