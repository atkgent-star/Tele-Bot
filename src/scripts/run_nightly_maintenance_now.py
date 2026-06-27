import sys
import os

# Fix path to allow importing src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.mlops.nightly_maintenance import NightlyMaintenance

if __name__ == "__main__":
    print("Bắt đầu huấn luyện toàn bộ Core Models...")
    nm = NightlyMaintenance()
    nm.execute_pipeline()
    print("Hoàn tất huấn luyện Core Models.")
