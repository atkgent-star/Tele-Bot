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

    # Đồng bộ Optuna DBs bằng merge script (KHÔNG GHI ĐÈ)
    source_db_dir = os.path.join(latest_job_dir, "models")
    target_db_dir = os.path.join(DINHSO_DIR, "models")
    
    if os.path.exists(source_db_dir):
        print(f"  ⚡ Đang tiến hành gộp an toàn Optuna DBs từ {source_db_dir}...")
        merge_script = os.path.join(DINHSO_DIR, "tools", "merge_optuna_db.py")
        try:
            subprocess.run([
                "python", merge_script,
                "--source", source_db_dir,
                "--target", target_db_dir
            ], check=True)
            print(f"  ✅ Đã gộp Lịch sử Optuna thành công, không mất data Local!")
        except Exception as e:
            print(f"  ❌ Lỗi khi gộp Optuna DBs: {e}")

    # Đồng bộ Champion (nếu có) - GAP-4 FIX: Kiểm tra qua Quality Gate
    champ_dir_src = os.path.join(latest_job_dir, "models_champion")
    champ_dir_dst = os.path.join(DINHSO_DIR, "models_champion")
    if os.path.exists(champ_dir_src):
        os.makedirs(champ_dir_dst, exist_ok=True)
        from src.quality_gate import evaluate_champion_candidate
        copied_cnt = 0
        for f in glob.glob(os.path.join(champ_dir_src, "*.json")):
            if any(pat in f for pat in ["_threshold", "_encode_maps", "_golden", "_strategy"]):
                continue
            verdict = evaluate_champion_candidate(f, champion_dir=champ_dir_dst)
            if verdict.passed:
                shutil.copy2(f, champ_dir_dst)
                # Copy accompanying metadata / encode_maps
                prefix_map = f.replace(".json", "_encode_maps.json")
                if os.path.exists(prefix_map):
                    shutil.copy2(prefix_map, champ_dir_dst)
                copied_cnt += 1
                print(f"  🏆 Sync Champion Passed: {os.path.basename(f)} ({verdict.summary})")
            else:
                print(f"  🚫 Skip Champion Invalid: {os.path.basename(f)} -> {verdict.reason}")
        print(f"  ✅ Đã đồng bộ {copied_cnt} Champion Models hợp lệ.")


def run_hub_client():
    print(f"\n📦 BƯỚC 2: ĐÓNG GÓI DINH SO CORE")
    os.chdir(DINHSO_DIR)
    
    try:
        from src.mlops.hub_client import _package_dataset
        _package_dataset()
        print("  ✅ Đã đóng gói thành công file dinhso_core.zip!")
    except Exception as e:
        print(f"  ❌ Lỗi đóng gói: {e}")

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
        
        print("\n⏳ Đang theo dõi tiến trình xử lý trên Kaggle...")
        dataset_id = "totnha/offline-data-dinh-so" # Fallback
        metadata_path = os.path.join(export_dir, "dataset-metadata.json")
        if os.path.exists(metadata_path):
            import json
            with open(metadata_path, 'r', encoding='utf-8') as f:
                meta = json.load(f)
                dataset_id = meta.get("id", dataset_id)
        
        max_retries = 30 # Tối đa 5 phút
        for i in range(max_retries):
            try:
                status_output = subprocess.check_output(
                    ["python", "-m", "kaggle", "datasets", "status", dataset_id],
                    text=True, stderr=subprocess.STDOUT
                )
                if "ready" in status_output.lower():
                    print("  ✅ Kaggle đã xử lý xong Dataset! Sẵn sàng mount.")
                    break
                else:
                    print(f"  ⏳ Kaggle status: {status_output.strip()} ... chờ thêm 10s")
            except subprocess.CalledProcessError as polle:
                print(f"  ⏳ Lỗi gọi API status: {polle.output.strip()} ... chờ thêm 10s")
            time.sleep(10)
        else:
            print("  ⚠️ Đã hết thời gian chờ an toàn (5 phút). Tiếp tục thực thi...")
        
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
    
    # 1. Tìm & Kéo đồ về từ 5 jobs mới nhất (chủ yếu là 3 shards của đợt chạy vừa xong)
    all_job_dirs = sorted(glob.glob(os.path.join(HUB_TEMP_DIR, "job_*")), key=os.path.basename)[-5:]
    if all_job_dirs:
        merged_any = set()  # tránh merge cùng 1 job_dir 2 lần
        for job_dir in all_job_dirs:
            if job_dir not in merged_any:
                sync_artifacts(job_dir)
                merged_any.add(job_dir)
    else:
        print("\n⚠️ Không tìm thấy Job nào trong thư mục temp. Bỏ qua bước đồng bộ.")
        
    # 2. Phải chạy đoạn đóng gói của hub_client trước để có file zip
    print(f"\n📦 BƯỚC 2: ĐÓNG GÓI DINH SO CORE")
    os.chdir(DINHSO_DIR)
    
    import src.mlops.hub_client as hc
    import shutil
    from datetime import datetime
    
    staging = "export_to_kaggle/staging"
    os.makedirs(staging, exist_ok=True)
    
    if os.path.exists(os.path.join(staging, "src")): shutil.rmtree(os.path.join(staging, "src"))
    shutil.copytree("src", os.path.join(staging, "src"), ignore=shutil.ignore_patterns('node_modules', '__pycache__', '__tests__', '__*__', '*.pyc'))
    
    # GAP-1 FIX: Ignore stale parquet cache files when packaging cache/
    if os.path.exists(os.path.join(staging, "cache")): shutil.rmtree(os.path.join(staging, "cache"))
    if os.path.exists("cache"): 
        shutil.copytree("cache", os.path.join(staging, "cache"), ignore=shutil.ignore_patterns('*.parquet', '*.pkl', 'features', 'feature_matrix*'))
    
    # GAP-9 FIX: Ignore *.db và *.sqlite Optuna để tránh upload gigabyte data
    # COUNCIL-REVIEW FIX: KHÔNG loại *.json vì champion models lưu dạng .json — thiếu chúng thì Kaggle cold start!
    if os.path.exists(os.path.join(staging, "models")): shutil.rmtree(os.path.join(staging, "models"))
    if os.path.exists("models"): 
        shutil.copytree("models", os.path.join(staging, "models"), ignore=shutil.ignore_patterns('*.db', '*.sqlite'))
        
    # FIX: Ensure models_champion is uploaded to Kaggle so M8 and A_allocator can train! (Dùng bộ lọc an toàn < 50MB)
    if os.path.exists(os.path.join(staging, "models_champion")): shutil.rmtree(os.path.join(staging, "models_champion"))
    if os.path.exists("models_champion"): 
        from src.mlops.packaging_utils import copy_champion_dir_filtered
        copy_champion_dir_filtered("models_champion", os.path.join(staging, "models_champion"))
    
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

    # GAP-10 FIX: Version Tag & Backup before push
    import json
    meta_path = "export_to_kaggle/dataset-metadata.json"
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            version_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            meta["title"] = f"offline-data-dinh-so {version_str}"
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)
            print(f"  🏷️ Updated dataset-metadata.json with version tag: {version_str}")
        except Exception as e:
            print(f"  ⚠️ Could not update dataset version tag: {e}")

    # 3. Push dataset
    push_dataset()
    
    # 4. Kích hoạt API
    submit_job()
    
    print("\n🎉 HOÀN TẤT AUTO-MLOPS! KAGGLE ĐANG CHẠY RỒI NHÉ!")

