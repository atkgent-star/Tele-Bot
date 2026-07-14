import os
import shutil

export_dir = r"E:\GrowMindset\Dinh so\export_to_kaggle"

print(f"Đang dọn dẹp thư mục: {export_dir}")
for item in os.listdir(export_dir):
    if item not in ["dataset-metadata.json", "dinhso_core.zip"]:
        item_path = os.path.join(export_dir, item)
        try:
            if os.path.isdir(item_path):
                shutil.rmtree(item_path)
                print(f" - Đã xóa thư mục rác: {item}")
            else:
                os.remove(item_path)
                print(f" - Đã xóa file rác: {item}")
        except Exception as e:
            print(f" Lỗi khi xóa {item}: {e}")

print("✅ Thư mục export_to_kaggle đã sạch sẽ! Giờ chỉ còn file ZIP nhẹ nhàng.")
