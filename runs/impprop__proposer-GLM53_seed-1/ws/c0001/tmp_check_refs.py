import json, os, sys, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "eval"))
from scorer import score_solution

answers = json.load(open(os.path.join(WS, "eval", "answers.json")))
for tid, sol in answers.items():
    tests = open(os.path.join(WS, "eval", "tests", tid + ".py")).read()
    ok, det = score_solution(sol, tests)
    print(tid, "PASS" if ok else "FAIL")
    if not ok:
        print("   ", det.replace("\n", " | ")[-300:])
