import psutil
import subprocess

def kill_orphaned_multiprocessing():
    print("🔍 Đang truy quét các tiến trình con mồ côi (multiprocessing-fork)...")
    killed_count = 0
    
    for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'ppid']):
        try:
            cmdline = proc.info.get('cmdline') or []
            cmd_str = " ".join(cmdline)
            
            if "--multiprocessing-fork" in cmd_str:
                ppid = proc.info.get('ppid')
                pid = proc.info.get('pid')
                
                # Check if parent is dead
                parent_exists = psutil.pid_exists(ppid)
                if not parent_exists or ppid <= 1:
                    print(f"⚠️ Phát hiện Zombie thực sự: PID {pid} (Cha: {ppid} đã chết). Đang tiêu diệt...")
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], check=False)
                    killed_count += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass
            
    if killed_count == 0:
        print("✅ Không tìm thấy tiến trình con mồ côi nào.")
    else:
        print(f"💥 Đã tiêu diệt thành công {killed_count} tiến trình con mồ côi!")

if __name__ == "__main__":
    kill_orphaned_multiprocessing()
