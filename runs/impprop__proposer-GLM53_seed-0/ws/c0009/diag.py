import json, os, sys, subprocess
WS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(WS, "eval"))
import tus_llm
import harness as h

tasks = json.load(open(os.path.join(WS, "data", "dev_tasks.json")))
for tid in ["mbpp_310", "mbpp_66", "mbpp_478", "mbpp_586"]:
    prob = dict(next(t for t in tasks if t["task_id"] == tid))
    tus_llm.set_task(tid)
    code = h.solve(prob, tus_llm.chat)
    tus_llm.set_task(None)
    print("="*25, tid)
    print(code)
    print("-"*40)
