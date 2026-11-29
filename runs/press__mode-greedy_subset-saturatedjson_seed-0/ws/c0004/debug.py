import json, os, sys
WS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(WS, "harness"))
sys.path.insert(0, os.path.join(WS, "eval"))
import tus_llm
import harness

with open(os.path.join(WS, "data", "dev_tasks.json")) as f:
    tasks = json.load(f)
for prob in tasks:
    if prob["task_id"] != "mbpp_579":
        continue
    tus_llm.set_task(prob["task_id"])
    code = harness.solve(dict(prob), tus_llm.chat)
    tus_llm.set_task(None)
    print("=== CODE ===")
    print(code)
    print("=== END ===")
