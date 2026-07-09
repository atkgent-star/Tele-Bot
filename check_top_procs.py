import psutil
import time

print("Top processes by Memory:")
processes = []
for p in psutil.process_iter(['pid', 'name', 'cmdline', 'memory_info', 'cpu_percent']):
    try:
        mem_mb = p.info['memory_info'].rss / (1024 * 1024)
        processes.append({
            'pid': p.info['pid'],
            'name': p.info['name'],
            'cmd': " ".join(p.info['cmdline']) if p.info['cmdline'] else "",
            'mem': mem_mb
        })
    except:
        pass

processes.sort(key=lambda x: x['mem'], reverse=True)
for p in processes[:10]:
    print(f"PID: {p['pid']}, RAM: {p['mem']:.2f} MB, CMD: {p['cmd'][:150]}")
