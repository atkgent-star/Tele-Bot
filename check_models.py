import os
import time
from datetime import datetime
import sys
sys.stdout.reconfigure(encoding='utf-8')

models_dir = 'cache/models'
if not os.path.exists(models_dir):
    print("Directory not found")
else:
    files = []
    for f in os.listdir(models_dir):
        if 'win' in f or 'latest' in f:
            filepath = os.path.join(models_dir, f)
            mtime = os.path.getmtime(filepath)
            files.append((f, mtime))
    
    files.sort(key=lambda x: x[1], reverse=True)
    
    print("Newest models:")
    for f, mtime in files[:20]:
        dt = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S')
        print(f"- {dt} : {f}")
