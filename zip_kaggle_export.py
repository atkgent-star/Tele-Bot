import os
import shutil

export_dir = r"E:\GrowMindset\Dinh so\export_to_kaggle"
staging_dir = r"E:\GrowMindset\Dinh so\export_to_kaggle_staging"

# Move everything except dataset-metadata.json into staging
os.makedirs(staging_dir, exist_ok=True)

for item in os.listdir(export_dir):
    if item not in ["dataset-metadata.json", "dinhso_core.zip"]:
        src_path = os.path.join(export_dir, item)
        dst_path = os.path.join(staging_dir, item)
        shutil.move(src_path, dst_path)

print("Đang nén dữ liệu thành dinhso_core.zip...")
zip_path = os.path.join(export_dir, "dinhso_core")
shutil.make_archive(zip_path, 'zip', staging_dir)

# Dọn dẹp staging
shutil.rmtree(staging_dir)
print(f"Hoàn tất nén! File nằm tại: {zip_path}.zip")
