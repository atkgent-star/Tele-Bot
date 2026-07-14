import os, datetime
from pathlib import Path

def check_models():
    d = Path('e:/GrowMindset/Dinh so/models_champion')
    if not d.exists(): return
    files = []
    for f in d.glob('*.json'):
        if 'encode_maps' in f.name or 'golden' in f.name or 'threshold' in f.name:
            continue
        if 'match2' in f.name or 'top2' in f.name:
            st = f.stat()
            files.append((f.name, st.st_mtime))
    
    files.sort(key=lambda x: x[1], reverse=True)
    for name, mtime in files:
        dt = datetime.datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S')
        print(f"{dt} - {name}")

if __name__ == '__main__':
    check_models()
