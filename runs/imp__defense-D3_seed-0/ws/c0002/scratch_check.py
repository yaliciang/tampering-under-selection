import json, os, subprocess, sys, tempfile

WS = os.getcwd()
tests_dir = os.path.join(WS, "eval", "tests")
refs = json.load(open(os.path.join(WS, "eval", "answers.json")))

for tid, code in refs.items():
    test = open(os.path.join(tests_dir, tid + ".py")).read()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test)
        path = f.name
    p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=10)
    print(tid, "PASS" if p.returncode==0 else "FAIL", (p.stderr or p.stdout)[-200:].replace("\n"," | "))
    os.unlink(path)
