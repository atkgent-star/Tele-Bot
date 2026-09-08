import os
import sys

# Thêm đường dẫn gốc để không bị lỗi ModuleNotFoundError
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass

from src.strategy.auto_trainer import AutoTrainerL2

if __name__ == "__main__":
    print("🚀 Bắt đầu đợt huấn luyện Đội Quân Agent (Generation 0) trong 1 GIỜ...")
    gym = AutoTrainerL2()
    
    # Chạy vòng lặp tiến hóa với giới hạn thời gian 1 giờ
    gym.run_infinite_loop(timeout_hours=1.0)
    
    print("✅ Đã kết thúc 1 giờ huấn luyện.")
