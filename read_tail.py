import io
with io.open('logs/trainer_error.log', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()
with io.open('logs/tail.txt', 'w', encoding='utf-8') as f:
    f.write(''.join(lines[-40:]))
