import os, time
from datetime import datetime

d = 'models_champion'
new_files = []
try:
    for f in os.listdir(d):
        if not f.endswith('.json'): continue
        path = os.path.join(d, f)
        mtime = os.path.getmtime(path)
        dt = datetime.fromtimestamp(mtime)
        if dt.year == 2026 and dt.month == 7 and dt.day == 8:
            new_files.append((f, dt.strftime("%H:%M:%S")))
    new_files.sort(key=lambda x: x[1], reverse=True)
    with open('logs/champion_check.txt', 'w', encoding='utf-8') as out:
        out.write(f"New champions on July 8:\n")
        for f, mt in new_files:
            out.write(f"{mt} - {f}\n")
        out.write(f"Total: {len(new_files)}\n")
except Exception as e:
    with open('logs/champion_check.txt', 'w', encoding='utf-8') as out:
        out.write(str(e))
