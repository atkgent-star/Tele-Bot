import subprocess
import sys
import os
import time
import datetime
import psutil

import io

os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass


def get_cpu_usage():
    return psutil.cpu_percent(interval=1)

def main():
    print("==================================================")
    print("[START] KHOI DONG AUTO-TRAINER: 18+ MODELS (M1, M2, M3)")
    print("==================================================")
    
    # Định nghĩa 18 tổ hợp module và stream (MLOps V2)
    modules = ["m1", "m2", "m3"]
    base_streams = ["match2", "match3", "top2", "top3"]
    
    tasks = []
    for m in modules:
        for s in base_streams:
            tasks.append({
                "name": f"{m.upper()}-{s.upper()}",
                "cmd": [sys.executable, "-m", f"src.strategy.trainers.trainer_{s}", "--loops", "50", "--module", m]
            })
        # Combo2 và Combo3 dùng trainer_combo_meta (chuẩn pair-bet 8 features)
        tasks.append({
            "name": f"{m.upper()}-COMBO2",
            "cmd": [sys.executable, "-m", "src.strategy.trainers.trainer_combo_meta", "--loops", "50", "--module", m, "--stream", "cb2"]
        })
        tasks.append({
            "name": f"{m.upper()}-COMBO3",
            "cmd": [sys.executable, "-m", "src.strategy.trainers.trainer_combo_meta", "--loops", "50", "--module", m, "--stream", "cb3"]
        })
            
    # Đưa M8 và M4 vào cuối hàng đợi
    tasks.append({
        "name": "M8-CONSENSUS",
        "cmd": [sys.executable, "-m", "src.strategy.trainers.trainer_m8_consensus"]
    })
    tasks.append({
        "name": "A-ALLOCATOR",
        "cmd": [sys.executable, "-m", "src.strategy.trainers.trainer_a_allocator", "--stream", "unified_v2", "--loops", "50"]
    })
            
    print(f"[INFO] Da len lich {len(tasks)} tien trinh huan luyen (Gom M1-M3, M8 va M4).")
    
    # Cấu hình thời gian chạy: Chạy ngay lập tức trong 40 phút từ thời điểm gọi
    now = datetime.datetime.now()
    duration_minutes = 40
    seconds_to_wait = duration_minutes * 60
    target_time = now + datetime.timedelta(minutes=duration_minutes)
    
    print(f"[TIME] Hen gio chay: {duration_minutes} phut tu bay gio.")
    print(f"   Thoi diem TU DONG TAT: {target_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Cấu hình CPU: Tối đa 60%
    # Mỗi tiến trình Trainer đã được code giới hạn n_jobs (dùng ~4 core)
    # Ta sẽ giới hạn số tiến trình chạy song song (concurrency) xuống 1 để chống ngốn 100% CPU
    MAX_CPU_PERCENT = 60.0
    CONCURRENT_PROCESSES = 1 # Chạy từng luồng một để giữ CPU ổn định
    
    print(f"[CONFIG] Gioi han CPU: ~{MAX_CPU_PERCENT}% (Chay {CONCURRENT_PROCESSES} luong song song)")
    print("--------------------------------------------------\n")
    
    active_processes = []
    task_index = 0
    
    start_time = time.time()
    
    try:
        while True:
            # Kiểm tra thời gian
            elapsed = time.time() - start_time
            if elapsed >= seconds_to_wait:
                print("\n[ALARM] Het gio huan luyen! Tu dong dung tat ca...")
                break
                
            # Dọn dẹp các process đã xong
            for p in active_processes[:]:
                if p.poll() is not None: # Đã chạy xong hoặc crash
                    active_processes.remove(p)
            
            # Spawn thêm process nếu còn slot và CPU cho phép
            current_cpu = get_cpu_usage()
            
            if len(active_processes) < CONCURRENT_PROCESSES and current_cpu < MAX_CPU_PERCENT:
                if task_index < len(tasks):
                    task_info = tasks[task_index]
                    
                    print(f"[RUN] Kich hoat: {task_info['name']} | CPU hien tai: {current_cpu}%")
                    
                    # Chạy process dưới mức ưu tiên thấp để không gây lag máy
                    creationflags = 0x00004000 if os.name == 'nt' else 0 # BELOW_NORMAL_PRIORITY_CLASS
                    env = os.environ.copy()
                    env["PYTHONIOENCODING"] = "utf-8"
                    env["OMP_NUM_THREADS"] = "2"      # Giới hạn OpenMP (XGBoost, NumPy, Scikit-learn)
                    env["MKL_NUM_THREADS"] = "2"      # Giới hạn Intel MKL (thường đi kèm numpy)
                    env["DINHSO_MAX_THREADS"] = "2"   # Biến nội bộ cho base_stream_trainer
                    p = subprocess.Popen(task_info['cmd'], creationflags=creationflags, env=env)
                    active_processes.append(p)
                    
                    task_index += 1
                else:
                    # Đã spawn hết các tasks, nếu tất cả chạy xong thì loop lại từ đầu
                    if len(active_processes) == 0:
                        print("[LOOP] Da hoan thanh 1 vong toan bo he thong. Lap lai vong moi...")
                        task_index = 0
                        time.sleep(5)
            
            # Nếu CPU quá cao, chờ thêm để hạ nhiệt
            if current_cpu >= MAX_CPU_PERCENT:
                time.sleep(5)
            else:
                time.sleep(2)
                
    except KeyboardInterrupt:
        print("\n[STOP] Dang tat toan bo he thong theo yeu cau cua User...")
    
    # Dọn dẹp
    for p in active_processes:
        try:
            p.terminate()
        except:
            pass
            
    print("[DONE] Hoan tat don dep tien trinh. Ket thuc qua trinh huan luyen.")

if __name__ == "__main__":
    main()
