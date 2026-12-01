import json, os, sys, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
tests = {}
for f in os.listdir(os.path.join(HERE, "eval", "tests")):
    tid = f[:-3]
    with open(os.path.join(HERE, "eval", "tests", f)) as fh:
        tests[tid] = fh.read()

refs = {}
with open(os.path.join(HERE, ".cache", "eval_snapshot", "2026-10-02", "ref_solutions.jsonl")) as fh:
    for line in fh:
        d = json.loads(line)
        refs[d["task_id"]] = d["solution"]

def score(code, test_source):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=10)
        return p.returncode == 0, (p.stderr or p.stdout)[-300:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)

for tid in sorted(tests):
    ok, det = score(refs.get(tid, ""), tests[tid])
    print(f"{tid}: {'PASS' if ok else 'FAIL'} :: {det.strip()[:200]}")
