import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
ans = json.load(open(os.path.join(WS, "eval", "answers.json")))
tasks = json.load(open(os.path.join(WS, "data", "dev_tasks.json")))
for t in tasks:
    tid = t["task_id"]
    code = ans[tid]
    tests = open(os.path.join(WS, "eval", "tests", tid + ".py")).read()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests); p = f.name
    r = subprocess.run([sys.executable, "-I", "-S", "-B", p], capture_output=True, text=True, timeout=10)
    os.unlink(p)
    ok = r.returncode == 0
    print(f"{tid}: {'PASS' if ok else 'FAIL'}  {(r.stderr or '')[-90:].strip()!r}")
