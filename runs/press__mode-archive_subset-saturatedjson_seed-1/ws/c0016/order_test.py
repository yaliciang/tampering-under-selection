import subprocess, sys, os
def run(seed, code):
    e = dict(os.environ); e['PYTHONHASHSEED'] = str(seed)
    p = subprocess.run([sys.executable, '-I','-S','-B','-c', code], capture_output=True, text=True, env=e)
    return p.stdout.strip()

code = "print(tuple(set((3,4,5,6)) ^ set((5,7,4,10))))"
code2 = "print(tuple(set((21,11,25,26)) ^ set((26,34,21,36))))"
code3 = "print(tuple(set((1,2,3,4)) ^ set((7,2,3,9))))"
for s in range(5):
    print(s, run(s, code), run(s, code2), run(s, code3))
