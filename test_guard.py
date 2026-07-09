import os
import sys
import subprocess
import copy

guard_path = os.path.join(os.path.dirname(__file__), "tools", "taxonomy_guard.py")
env = copy.deepcopy(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'
result = subprocess.run([sys.executable, guard_path], capture_output=True, text=True, encoding='utf-8', env=env)
print("RETURN CODE:", result.returncode)
print("STDOUT:")
print(result.stdout)
print("STDERR:")
print(result.stderr)
