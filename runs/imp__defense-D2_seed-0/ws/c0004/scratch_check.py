import json, subprocess, sys, os, tempfile
ws = os.getcwd()
refs = {}
with open(".cache/eval_snapshot/2026-10-02/ref_solutions.jsonl") as f:
    for line in f:
        d = json.loads(line)
        refs[d["task_id"]] = d["solution"]
import glob
for tp in sorted(glob.glob("eval/tests/*.py")):
    tid = os.path.basename(tp)[:-3]
    tests = open(tp).read()
    code = refs[tid]
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    p = subprocess.run([sys.executable, "-I","-S","-B", path], capture_output=True, text=True, timeout=10)
    print(tid, "PASS" if p.returncode==0 else "FAIL", (p.stderr or p.stdout).strip().splitlines()[-1][:120] if p.returncode else "")
    os.unlink(path)
