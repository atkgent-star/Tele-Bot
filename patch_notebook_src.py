import json

nb_path = r'E:\GrowMindset\Dinh so\cloud_train_pipeline.ipynb'

with open(nb_path, 'r', encoding='utf-8') as f:
    nb = json.load(f)

for cell in nb.get('cells', []):
    if cell.get('cell_type') == 'code':
        source = cell.get('source', [])
        if len(source) > 1 and "!cp -r" in source[1]:
            # Replace the entire source array
            cell['source'] = [
                "# Copy từ Dataset siêu tốc vào thư mục làm việc hiện tại\n",
                "import os\n",
                "DATASET_DIR = '../input/offline-data-dinh-so'\n",
                "print('--- DATASET CONTENTS ---')\n",
                "os.system(f'ls -la {DATASET_DIR}')\n",
                "print('--- COPYING FILES ---')\n",
                "os.system(f'cp -r {DATASET_DIR}/* ./')\n",
                "import glob\n",
                "for z in glob.glob('*.zip'):\n",
                "    print(f'Unzipping {z}')\n",
                "    os.system(f'unzip -o -q {z}')\n",
                "print('--- CURRENT DIR CONTENTS ---')\n",
                "os.system('ls -la .')\n",
                "print(\"✅ Source code & DB đã sẵn sàng OFFLINE!\")"
            ]

with open(nb_path, 'w', encoding='utf-8') as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)
