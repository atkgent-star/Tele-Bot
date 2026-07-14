import json

nb_path = r'E:\GrowMindset\Dinh so\cloud_train_pipeline.ipynb'

with open(nb_path, 'r', encoding='utf-8') as f:
    nb = json.load(f)

for cell in nb.get('cells', []):
    if cell.get('cell_type') == 'code':
        source = cell.get('source', [])
        new_source = []
        for line in source:
            if line.strip().startswith('!pip install'):
                print(f"Removing line: {line.strip()}")
            else:
                new_source.append(line)
        cell['source'] = new_source

with open(nb_path, 'w', encoding='utf-8') as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)

print("Xóa xong các lệnh pip!")
