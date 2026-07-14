import os
import shutil
import glob
import subprocess
import time

# --- CẤU HÌNH ĐƯỜNG DẪN ---
DINHSO_DIR = os.path.dirname(os.path.abspath(__file__))
HUB_TEMP_DIR = os.path.abspath(os.path.join(DINHSO_DIR, "../Cloud GPU Hub/registry/temp"))

def get_latest_job_dir():
    job_dirs = glob.glob(os.path.join(HUB_TEMP_DIR, "job_*"))
    if not job_dirs:
        return None
    # Sắp xếp theo tên folder (vì tên có chứa timestamp YYYYMMDD_HHMMSS)
    return max(job_dirs, key=os.path.basename)

def sync_artifacts(latest_job_dir):
    print(f"\n🔄 BƯỚC 1: ĐỒNG BỘ ARTIFACTS TỪ {os.path.basename(latest_job_dir)}")
    
    # Đồng bộ Cemetery
    cem_src = os.path.join(latest_job_dir, "cache", "evolution_cemetery.jsonl")
    cem_dst = os.path.join(DINHSO_DIR, "cache", "evolution_cemetery.jsonl")
    if os.path.exists(cem_src):
        os.makedirs(os.path.dirname(cem_dst), exist_ok=True)
        shutil.copy2(cem_src, cem_dst)
        print(f"  ✅ Đã đồng bộ Nghĩa trang (Cemetery).")

    # Đồng bộ Optuna DB
    optuna_src = os.path.join(latest_job_dir, "models", "optuna_wfo_top2.db")
    optuna_dst = os.path.join(DINHSO_DIR, "models", "optuna_wfo_top2.db")
    if os.path.exists(optuna_src):
        os.makedirs(os.path.dirname(optuna_dst), exist_ok=True)
        shutil.copy2(optuna_src, optuna_dst)
        print(f"  ✅ Đã đồng bộ Lịch sử Optuna.")

    # Đồng bộ Champion (nếu có)
    champ_dir_src = os.path.join(latest_job_dir, "models_champion")
    champ_dir_dst = os.path.join(DINHSO_DIR, "models_champion")
    if os.path.exists(champ_dir_src):
        os.makedirs(champ_dir_dst, exist_ok=True)
        for f in glob.glob(os.path.join(champ_dir_src, "*")):
            shutil.copy2(f, champ_dir_dst)
        print(f"  ✅ Đã đồng bộ Champion Models.")

def run_hub_client():
    print(f"\n📦 BƯỚC 2: ĐÓNG GÓI DINH SO CORE")
    os.chdir(DINHSO_DIR)
    
    # Sửa file hub_client một chút bằng cách truyền ENV để không tự động gọi API submit
    env = os.environ.copy()
    env["SKIP_SUBMIT"] = "1"
    
    # Do hub_client.py hiện tại vừa đóng gói vừa submit, ta tạm thời dùng subprocess gọi hàm đóng gói
    # Thực ra, ta có thể tự gọi lệnh Python để đóng gói.
    # Nhưng vì hub_client_py đang gọi submit_ml_job ở cuối file, ta sẽ chạy Kaggle Dataset Update trước!
    pass

def push_dataset():
    print(f"\n☁️ BƯỚC 3: ĐẨY DATASET (dinhso_core.zip) LÊN KAGGLE")
    # Yêu cầu phải đóng gói xong thì dinhso_core.zip mới có trong export_to_kaggle
    export_dir = os.path.join(DINHSO_DIR, "export_to_kaggle")
    
    cmd = [
        "python", "-m", "kaggle", "datasets", "version", 
        "-p", export_dir, 
        "-m", "Auto Sync & Update from MLOps"
    ]
    
    try:
        subprocess.run(cmd, check=True)
        print("  ✅ Đã upload thành công Dataset lên Kaggle!")
        
        print("\n⏳ Chờ 15 giây để Kaggle xử lý Dataset trước khi kích hoạt Kernel...")
        time.sleep(15)
        
    except subprocess.CalledProcessError as e:
        print(f"  ❌ Lỗi khi upload Dataset. Kaggle báo lỗi: {e}")
        exit(1)

def submit_job():
    print(f"\n🚀 BƯỚC 4: KÍCH HOẠT HUẤN LUYỆN TRÊN CLOUD GPU HUB")
    # Gọi hub_client.py bình thường để nó đóng gói lại lần nữa (rất nhanh) và submit API
    cmd = ["python", "-m", "src.mlops.hub_client"]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"  ❌ Lỗi khi kích hoạt Cloud GPU Hub: {e}")

if __name__ == "__main__":
    print("==================================================")
    print("   DINH SO - FULLY AUTOMATED MLOPS PIPELINE")
    print("==================================================")
    
    # 1. Tìm & Kéo đồ về
    latest = get_latest_job_dir()
    if latest:
        sync_artifacts(latest)
    else:
        print("\n⚠️ Không tìm thấy Job nào trong thư mục temp. Bỏ qua bước đồng bộ.")
        
    # 2. Phải chạy đoạn đóng gói của hub_client trước để có file zip
    print(f"\n📦 BƯỚC 2: ĐÓNG GÓI DINH SO CORE")
    os.chdir(DINHSO_DIR)
    
    # Chạy đoạn code Python trực tiếp để chỉ đóng gói mà ko gọi API
    pack_script = """
import os, sys
sys.path.append(os.getcwd())
try:
    from src.mlops.hub_client import submit_ml_job
    # Sửa hàm submit_ml_job để nó chỉ đóng gói rồi return
except ImportError:
    pass
"""
    # Thay vì thế, ta sẽ tạm thời chạy hub_client bình thường!
    # NHƯNG nếu ta chạy hub_client bình thường, nó sẽ đóng gói VÀ submit API LUÔN!
    # Mà nếu nó submit API luôn thì Kaggle sẽ dùng Dataset CŨ vì ta CHƯA push dataset mới!
    
    # Sửa nhanh: Ta sẽ đóng gói bằng Python code ở đây luôn
    import src.mlops.hub_client as hc
    import shutil
    
    staging = "export_to_kaggle/staging"
    os.makedirs(staging, exist_ok=True)
    
    if os.path.exists(os.path.join(staging, "src")): shutil.rmtree(os.path.join(staging, "src"))
    shutil.copytree("src", os.path.join(staging, "src"), ignore=shutil.ignore_patterns('node_modules', '__pycache__', '__tests__', '__*__', '*.pyc'))
    
    if os.path.exists(os.path.join(staging, "cache")): shutil.rmtree(os.path.join(staging, "cache"))
    if os.path.exists("cache"): shutil.copytree("cache", os.path.join(staging, "cache"))
    
    if os.path.exists(os.path.join(staging, "models")): shutil.rmtree(os.path.join(staging, "models"))
    if os.path.exists("models"): shutil.copytree("models", os.path.join(staging, "models"), ignore=shutil.ignore_patterns('*.json'))
    
    import sqlite3
    db_dest = os.path.join(staging, "dinhso.db")
    shutil.copy2("dinhso.db", db_dest)
    try:
        conn = sqlite3.connect(db_dest)
        conn.isolation_level = None
        conn.execute("VACUUM;")
        conn.close()
    except Exception as e:
        print(f"Vacuum error: {e}")
        
    shutil.make_archive("export_to_kaggle/dinhso_core", 'zip', staging)
    shutil.rmtree(staging)
    print("  ✅ Đóng gói thành công dinhso_core.zip")

    # 3. Push dataset
    push_dataset()
    
    # 4. Kích hoạt API
    submit_job()
    
    print("\n🎉 HOÀN TẤT AUTO-MLOPS! KAGGLE ĐANG CHẠY RỒI NHÉ!")
