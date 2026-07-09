import sys
with open('src/dinhso_engine.py', encoding='utf-8') as f:
    for i, line in enumerate(f):
        if 'subprocess.Popen' in line:
            print(f"{i+1}: {line.strip()}")
