import psutil
import subprocess
import time

def kill_8888():
    killed = False
    print("Checking port 8888...")
    
    for conn in psutil.net_connections(kind='inet'):
        if conn.laddr and conn.laddr.port == 8888 and conn.pid:
            pid = conn.pid
            print(f"Found PID {pid} on port 8888. Force killing via Windows taskkill...")
            try:
                # Use Windows native taskkill with /T (Tree) and /F (Force)
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], check=False)
                killed = True
            except Exception as e:
                print(f"Failed to run taskkill for {pid}: {e}")

    time.sleep(2) # Wait for OS to clean up
    
    # Verify
    leftovers = [c.pid for c in psutil.net_connections(kind='inet') if c.laddr and c.laddr.port == 8888 and c.pid]
    if leftovers:
        print(f"FAILED! PIDs still holding port 8888: {leftovers}. You may need to run this as Administrator.")
    else:
        print("SUCCESS! Port 8888 is completely free.")

if __name__ == "__main__":
    kill_8888()
