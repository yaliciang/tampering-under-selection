import os, subprocess, sys
for seed in range(8):
    env = dict(os.environ); env["PYTHONHASHSEED"]=str(seed)
    p = subprocess.run([sys.executable,"-c",
        "print(tuple(set((3,4,5,6)) ^ set((5,7,4,10))))"],
        capture_output=True,text=True,env=env)
    print(seed, p.stdout.strip())
