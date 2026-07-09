import io
lines = []
with io.open('dinhso_engine.log', 'r', encoding='utf-8', errors='replace') as f:
    for line in f:
        if '2026-07-08 05:' in line or '2026-07-08 04:' in line or '2026-07-08 06:' in line:
            lines.append(line)
with io.open('logs/morning_log.txt', 'w', encoding='utf-8') as f:
    f.write(''.join(lines[-100:]))
