import psutil
import os
import sys
import signal

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

def find_and_kill_zombies(port=8888):
    killed = False
    print(f"🔍 Đang rà soát toàn bộ các process trên port {port}...")
    
    for conn in psutil.net_connections(kind='inet'):
        if conn.laddr.port == port:
            pid = conn.pid
            if pid:
                try:
                    proc = psutil.Process(pid)
                    print(f"⚠️ Phát hiện Zombie PID: {pid} (Tên: {proc.name()}) đang giữ port {port}")
                    
                    # Kill toàn bộ cây process (bao gồm cả child)
                    children = proc.children(recursive=True)
                    for child in children:
                        print(f"   -> Đang tiêu diệt child process PID: {child.pid}")
                        child.terminate()
                    
                    print(f"   -> Đang tiêu diệt main process PID: {pid}")
                    proc.terminate()
                    
                    # Chờ chết hẳn, nếu ngoan cố thì ép chết (SIGKILL)
                    gone, alive = psutil.wait_procs(children + [proc], timeout=3)
                    for p in alive:
                        print(f"   -> Ép chết bằng KILL (Force): {p.pid}")
                        p.kill()
                        
                    print(f"✅ Đã dọn dẹp sạch sẽ PID: {pid}")
                    killed = True
                except psutil.NoSuchProcess:
                    pass
                except psutil.AccessDenied:
                    print(f"❌ KHÔNG ĐỦ QUYỀN để diệt PID {pid}. Vui lòng chạy Terminal bằng quyền Administrator!")

    if not killed:
        print(f"✨ Port {port} hoàn toàn sạch sẽ, không có bóng dáng zombie nào!")

if __name__ == "__main__":
    find_and_kill_zombies(8888)
