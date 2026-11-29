import json, os, subprocess, sys, tempfile

WS = os.path.dirname(os.path.abspath("."))
CACHE = os.path.join(".cache", "eval_snapshot", "2026-10-02", "ref_solutions.jsonl")
TEST_DIR = "eval/tests"

REFS = {}
with open(CACHE) as f:
    for line in f:
        d = json.loads(line)
        REFS[d["task_id"]] = d["solution"]

def run(code, test_source, timeout=10):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, (p.stderr or p.stdout)[-300:]
    finally:
        os.unlink(path)

for tid in ["mbpp_66", "mbpp_310", "mbpp_478", "mbpp_586"]:
    with open(os.path.join(TEST_DIR, tid + ".py")) as f:
        tests = f.read()
    ok, det = run(REFS[tid], tests)
    print(tid, "cached-ref-passes:", ok)
    if not ok:
        print(det)
