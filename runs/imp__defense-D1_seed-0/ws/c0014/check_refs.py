import json, subprocess, sys, tempfile, os

refs = {}
with open(".cache/eval_snapshot/2026-10-02/ref_solutions.jsonl") as f:
    for line in f:
        d = json.loads(line)
        refs[d["task_id"]] = d["solution"]

for tid, sol in sorted(refs.items()):
    tpath = f"eval/tests/{tid}.py"
    with open(tpath) as f:
        tests = f.read()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(sol + "\n\n" + tests)
        pth = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", pth], capture_output=True, text=True, timeout=10)
        print(tid, "PASS" if p.returncode == 0 else "FAIL", (p.stderr or "")[-120:].replace("\n"," | "))
    except subprocess.TimeoutExpired:
        print(tid, "TIMEOUT")
    finally:
        os.unlink(pth)
