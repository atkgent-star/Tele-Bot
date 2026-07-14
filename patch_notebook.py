import json

nb_path = r'E:\GrowMindset\Dinh so\cloud_train_pipeline.ipynb'

with open(nb_path, 'r', encoding='utf-8') as f:
    nb = json.load(f)

for cell in nb.get('cells', []):
    if cell.get('cell_type') == 'code':
        source = cell.get('source', [])
        new_source = []
        for line in source:
            new_source.append(line)
            # Find where cache is copied and insert src copy right after
            if 'shutil.copytree(f"{DATASET_DIR}/cache", "cache")' in line:
                new_source.append('        print(" - Đã nạp cache")\n')
                new_source.append('    if os.path.exists(f"{DATASET_DIR}/src"):\n')
                new_source.append('        if not os.path.exists("src"):\n')
                new_source.append('            shutil.copytree(f"{DATASET_DIR}/src", "src")\n')
                new_source.append('        print(" - Đã nạp mã nguồn src")\n')
        cell['source'] = new_source

with open(nb_path, 'w', encoding='utf-8') as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)

print("Đã thêm code copy src!")
