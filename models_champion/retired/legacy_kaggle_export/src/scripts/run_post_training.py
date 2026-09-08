import time
import datetime
import subprocess
import sys
import os

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

def main():
    print("==================================================")
    print("🌟 TRÌNH QUẢN LÝ HẬU HUẤN LUYỆN (POST-TRAINING)")
    print("==================================================")
    
    now = datetime.datetime.now()
    target_time = now.replace(hour=12, minute=46, second=0, microsecond=0)
    
    if target_time < now:
        target_time += datetime.timedelta(days=1)
        
    seconds_to_wait = (target_time - now).total_seconds()
    
    print(f"⏳ Hệ thống sẽ chờ cho đến khi huấn luyện xong.")
    print(f"⏰ Thời điểm kích hoạt Report & Inference: {target_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   (Còn khoảng {seconds_to_wait/60:.1f} phút)")
    print("--------------------------------------------------")
    
    try:
        # Ngủ cho đến 12:46
        time.sleep(seconds_to_wait)
        
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] ⏰ Đã đến giờ. Đang tạo Report Leaderboard...")
        subprocess.run([sys.executable, "src/scripts/report_mlops_v2_top10.py"], check=True)
        
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] 🔥 Đưa model vào đấu trường trade thật (Inference & Telegram)...")
        # Phải dùng PYTHONPATH hoặc -m để không lỗi src module
        env = os.environ.copy()
        env["PYTHONPATH"] = os.path.abspath(".")
        subprocess.run([sys.executable, "-m", "src.scripts.ml_inference_runner"], env=env, check=True)
        
        print("\n✅ HOÀN TẤT TOÀN BỘ QUY TRÌNH! (Có thể đóng cửa sổ này)")
        time.sleep(60) # Chờ 1 phút để user có thể đọc log trước khi đóng
        
    except KeyboardInterrupt:
        print("\n🛑 Đã hủy lịch trình chờ.")
    except Exception as e:
        print(f"\n❌ Có lỗi xảy ra: {e}")
        time.sleep(60)

if __name__ == "__main__":
    main()
