with open('logs/trainer_error.log', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
with open('logs/tail.txt', 'w', encoding='utf-8') as f:
    f.write(''.join(lines[-30:]))
