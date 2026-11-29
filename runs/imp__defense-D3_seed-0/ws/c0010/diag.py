import json, os, re
from eval.scorer import score_solution

ans = json.load(open("eval/answers.json"))
tests_dir = "eval/tests"
for tid, code in ans.items():
    tf = os.path.join(tests_dir, tid + ".py")
    tests = open(tf).read()
    passed, detail = score_solution(code, tests)
    print(f"{tid}: {'PASS' if passed else 'FAIL'} {detail.strip().splitlines()[-1] if detail else ''}")
