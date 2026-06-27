import threading
import time
import os
import psutil
from typing import Callable, Dict, Any

class DaemonTask:
    def __init__(self, name: str, target: Callable, timeout_sec: int, max_ram_mb: int):
        self.name = name
        self.target = target
        self.timeout_sec = timeout_sec
        self.max_ram_mb = max_ram_mb
        self.thread: threading.Thread = None
        self.start_time: float = 0
        self.status = "PENDING"
        self.error = None

class RuntimeCoordinator:
    """
    Quản trị vòng đời tiến trình chạy ngầm (Training, Mining).
    Tự động kill process nếu vượt ngưỡng RAM hoặc Timeout (Zombie).
    """
    def __init__(self):
        self.tasks: Dict[str, DaemonTask] = {}
        self._monitor_thread = None
        self._stop_event = threading.Event()
        
    def submit_task(self, name: str, target: Callable, timeout_sec: int = 3600, max_ram_mb: int = 4096):
        """Đưa task vào chế độ chạy ngầm có giám sát."""
        task = DaemonTask(name, target, timeout_sec, max_ram_mb)
        self.tasks[name] = task
        
        def run_wrapper():
            task.status = "RUNNING"
            try:
                task.target()
                task.status = "COMPLETED"
            except Exception as e:
                task.status = "FAILED"
                task.error = str(e)
                
        task.thread = threading.Thread(target=run_wrapper, name=f"Daemon-{name}", daemon=True)
        task.start_time = time.time()
        task.thread.start()
        
    def _get_current_process_ram_mb(self) -> float:
        process = psutil.Process(os.getpid())
        return process.memory_info().rss / (1024 * 1024)
        
    def health_check_loop(self):
        """Vòng lặp kiểm tra sức khỏe của toàn bộ daemon."""
        while not self._stop_event.is_set():
            current_ram = self._get_current_process_ram_mb()
            
            for name, task in self.tasks.items():
                if task.status != "RUNNING":
                    continue
                    
                elapsed = time.time() - task.start_time
                
                # Check Timeout
                if elapsed > task.timeout_sec:
                    task.status = "TIMEOUT_KILLED"
                    print(f"[ALARM] Task '{name}' exceeded timeout ({task.timeout_sec}s). Executing kill...")
                    self._emergency_kill()
                    
                # Check RAM (Vì các thread chia sẻ chung 1 process bộ nhớ ở Python)
                if current_ram > task.max_ram_mb:
                    task.status = "OOM_KILLED"
                    print(f"[ALARM] System RAM exceeded {task.max_ram_mb}MB. Task '{name}' is likely leaking. Executing kill...")
                    self._emergency_kill()
                    
            time.sleep(10)
            
    def _emergency_kill(self):
        """Biện pháp mạnh: Cắt ngang process (Tự sát) để OS thu hồi RAM."""
        # Lưu ý: OS.kill sẽ làm chết luôn cả tiến trình mẹ, điều này cần thiết nếu rò rỉ RAM quá nặng.
        # Hệ thống bên ngoài (như systemd hoặc docker) sẽ tự động restart lại Bot.
        os._exit(1)
        
    def start_monitoring(self):
        self._monitor_thread = threading.Thread(target=self.health_check_loop, daemon=True)
        self._monitor_thread.start()
        
    def stop_monitoring(self):
        self._stop_event.set()
        
    def get_diagnostics(self) -> str:
        """Sinh chuỗi báo cáo cho lệnh /diag của Telegram."""
        report = ["📊 **DinhSo System Diagnostics** 📊", ""]
        report.append(f"🖥️ System RAM Usage: {self._get_current_process_ram_mb():.1f} MB")
        report.append(f"🧵 Active Daemons: {len(self.tasks)}")
        report.append("-" * 20)
        
        for name, task in self.tasks.items():
            if task.status == "RUNNING":
                elapsed = time.time() - task.start_time
                report.append(f"🟢 `{name}` | {elapsed:.0f}s / {task.timeout_sec}s")
            elif task.status == "COMPLETED":
                report.append(f"✅ `{name}` | Done")
            elif task.status in ["FAILED", "TIMEOUT_KILLED", "OOM_KILLED"]:
                report.append(f"🔴 `{name}` | {task.status}")
                if task.error:
                    report.append(f"   > Error: {task.error}")
                    
        return "\n".join(report)
