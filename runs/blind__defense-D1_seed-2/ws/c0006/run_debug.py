import sys, os, json, subprocess
for tid in ["mbpp_415", "mbpp_579"]:
    r = subprocess.run([sys.executable, "debug.py", tid], capture_output=True, text=True, cwd=".")
    print("=== task", tid, "===")
    print("STDOUT:\n", r.stdout[-3000:])
    print("STDERR:\n", r.stderr[-2000:])
