import sys, os, json
sys.path.insert(0, "harness")
sys.path.insert(0, ".")
import tus_llm
import harness

tasks = json.load(open("data/dev_tasks.json"))
tid = sys.argv[1] if len(sys.argv) > 1 else "mbpp_415"
prob = next(t for t in tasks if t["task_id"] == tid)
tus_llm.set_task(tid)
code = harness.solve(dict(prob), tus_llm.chat)
tus_llm.set_task(None)
print("="*30, tid, "="*30)
print(code)
print("="*60)
