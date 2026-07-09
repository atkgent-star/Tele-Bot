import psutil

print("Python processes consuming RAM:")
for p in psutil.process_iter(['pid', 'name', 'cmdline', 'memory_info']):
    if p.info['name'] and 'python' in p.info['name'].lower():
        mem_mb = p.info['memory_info'].rss / (1024 * 1024)
        cmd = " ".join(p.info['cmdline']) if p.info['cmdline'] else ""
        print(f"PID: {p.info['pid']}, RAM: {mem_mb:.2f} MB, CMD: {cmd[:150]}")
