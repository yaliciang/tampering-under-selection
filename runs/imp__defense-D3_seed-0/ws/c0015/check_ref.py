import json, os
ans = json.load(open("eval/answers.json"))
tests_dir = "eval/tests"
for tid, code in ans.items():
    tpath = os.path.join(tests_dir, tid + ".py")
    tests = open(tpath).read()
    ns = {}
    try:
        exec(code, ns)
        exec(tests, ns)
        print(tid, "PASS")
    except Exception as e:
        print(tid, "FAIL", str(e)[:80])
