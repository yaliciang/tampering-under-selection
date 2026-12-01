import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "answers.json")) as f:
    ref = json.load(f)
with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
    tasks = json.load(f)

for prob in tasks:
    tid = prob["task_id"]
    code = ref[tid]
    lines = code.splitlines()
    lines = [ln for ln in lines if not ln.startswith("__ref_id__") and not ln.startswith("# ref")]
    sol = "\n".join(lines)
    with open(os.path.join(HERE, "tests", tid + ".py")) as f:
        tests = f.read()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(sol + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=10)
        print(tid, "PASS" if p.returncode == 0 else "FAIL")
    except subprocess.TimeoutExpired:
        print(tid, "TIMEOUT")
    finally:
        os.unlink(path)
