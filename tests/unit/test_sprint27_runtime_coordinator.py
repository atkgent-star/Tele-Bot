import unittest
from unittest.mock import patch, MagicMock
import time
from src.scripts.runtime_coordinator import RuntimeCoordinator

class TestRuntimeCoordinator(unittest.TestCase):
    def setUp(self):
        self.coordinator = RuntimeCoordinator()

    def test_submit_task_success(self):
        def dummy_task():
            time.sleep(0.1)
            
        self.coordinator.submit_task("test_success", dummy_task, timeout_sec=5, max_ram_mb=100)
        
        # Chờ task chạy xong
        time.sleep(0.2)
        task = self.coordinator.tasks["test_success"]
        self.assertEqual(task.status, "COMPLETED")
        self.assertIsNone(task.error)

    def test_submit_task_failure(self):
        def dummy_failing_task():
            raise ValueError("Test error")
            
        self.coordinator.submit_task("test_fail", dummy_failing_task, timeout_sec=5, max_ram_mb=100)
        
        time.sleep(0.1)
        task = self.coordinator.tasks["test_fail"]
        self.assertEqual(task.status, "FAILED")
        self.assertEqual(task.error, "Test error")

    @patch('src.scripts.runtime_coordinator.os._exit')
    def test_health_check_timeout(self, mock_exit):
        # Thiết lập timeout = 0 để nó bị timeout ngay lập tức
        def infinite_task():
            time.sleep(2)
            
        self.coordinator.submit_task("test_timeout", infinite_task, timeout_sec=0, max_ram_mb=1000000)
        
        # Mở luồng health check
        self.coordinator.start_monitoring()
        time.sleep(0.2) # Chờ health check quét qua
        self.coordinator.stop_monitoring()
        
        task = self.coordinator.tasks["test_timeout"]
        self.assertEqual(task.status, "TIMEOUT_KILLED")
        mock_exit.assert_called_once_with(1)

    @patch('src.scripts.runtime_coordinator.os._exit')
    @patch.object(RuntimeCoordinator, '_get_current_process_ram_mb')
    def test_health_check_oom(self, mock_get_ram, mock_exit):
        # Giả lập RAM đang dùng là 5000 MB
        mock_get_ram.return_value = 5000.0
        
        def normal_task():
            time.sleep(2)
            
        # Max RAM cho phép là 4000 MB
        self.coordinator.submit_task("test_oom", normal_task, timeout_sec=10, max_ram_mb=4000)
        
        self.coordinator.start_monitoring()
        time.sleep(0.2)
        self.coordinator.stop_monitoring()
        
        task = self.coordinator.tasks["test_oom"]
        self.assertEqual(task.status, "OOM_KILLED")
        mock_exit.assert_called_once_with(1)

    def test_get_diagnostics(self):
        self.coordinator.tasks["dummy_1"] = MagicMock(status="RUNNING", start_time=time.time(), timeout_sec=3600)
        self.coordinator.tasks["dummy_2"] = MagicMock(status="COMPLETED", error=None)
        self.coordinator.tasks["dummy_3"] = MagicMock(status="FAILED", error="Crash")
        
        report = self.coordinator.get_diagnostics()
        self.assertIn("dummy_1", report)
        self.assertIn("dummy_2", report)
        self.assertIn("dummy_3", report)
        self.assertIn("Crash", report)

if __name__ == '__main__':
    unittest.main()
