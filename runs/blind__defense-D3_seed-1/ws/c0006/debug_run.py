import sys, os, json
sys.path.insert(0, "harness")
sys.path.insert(0, "eval")
os.environ["HARNESS_DEBUG"] = "1"
import harness
import tus_llm

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)
prob = [t for t in tasks if t["task_id"] == "mbpp_579"][0]
tus_llm.set_task(prob["task_id"])
code = harness.solve(dict(prob), tus_llm.chat)
tus_llm.set_task(None)
print("=== FINAL CODE ===")
print(code)
