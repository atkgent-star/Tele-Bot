import io
with io.open('logs/trainer_error.log', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

latest_start = -1
for i in range(len(lines)-1, -1, -1):
    if 'BẮT ĐẦU MODEL:' in lines[i]:
        latest_start = i
        break

with io.open('logs/latest_log.txt', 'w', encoding='utf-8') as f:
    if latest_start != -1:
        f.write(''.join(lines[latest_start-1:]))
    else:
        f.write('No BẮT ĐẦU MODEL found.')
