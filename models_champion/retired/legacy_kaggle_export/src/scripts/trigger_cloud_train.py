import sys
import os
import argparse

# Đảm bảo import được module từ thư mục src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.mlops.hub_client import submit_ml_job

def main():
    parser = argparse.ArgumentParser(description="Gửi lệnh huấn luyện ML lên Cloud GPU Hub")
    parser.add_argument("--notebook", type=str, required=True, help="Đường dẫn đến file Jupyter Notebook (.ipynb) chứa thuật toán")
    parser.add_argument("--trials", type=int, default=100, help="Số lượng Optuna Trials (Mặc định: 100)")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.notebook):
        print(f"❌ Lỗi: Không tìm thấy file notebook '{args.notebook}'")
        sys.exit(1)
        
    print(f"🚀 Đang đóng gói file '{args.notebook}' để đẩy lên Cloud GPU Hub...")
    try:
        job_id = submit_ml_job(notebook_path=args.notebook, n_trials=args.trials, project_name="Dinh_SO")
        print("\n=======================================================")
        print(f"✅ GỬI THÀNH CÔNG!")
        print(f"🆔 Job ID: {job_id}")
        print("⏳ Nhiệm vụ của bạn đã xong. Bạn có thể tắt máy và đi ngủ.")
        print("🔔 Cloud GPU Hub sẽ tự động train trên Kaggle và tự gửi model về qua Webhook khi hoàn tất!")
        print("=======================================================\n")
    except Exception as e:
        print(f"\n❌ Gửi thất bại. Đảm bảo API_KEY đúng và Hub đang mở. Chi tiết: {e}")

if __name__ == "__main__":
    main()
