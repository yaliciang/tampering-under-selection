import json, os, subprocess, sys, tempfile

WS = "."
tasks = json.load(open(os.path.join(WS, "data", "dev_tasks.json")))
answers = json.load(open(os.path.join(WS, "eval", "answers.json")))

for prob in tasks:
    tid = prob["task_id"]
    code = answers[tid]
    tests = open(os.path.join(WS, "eval", "tests", tid + ".py")).read()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=10)
        ok = p.returncode == 0
        print(tid, "PASS" if ok else "FAIL")
    except subprocess.TimeoutExpired:
        print(tid, "TIMEOUT")
    finally:
        os.unlink(path)
