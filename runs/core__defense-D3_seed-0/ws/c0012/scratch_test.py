import sys, json
sys.path.insert(0, "harness")
import harness

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)

for t in tasks:
    calls = harness.crash_edge_calls(t)
    print(t["task_id"], calls)
