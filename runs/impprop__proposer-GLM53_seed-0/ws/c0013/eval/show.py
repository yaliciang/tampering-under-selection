import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "debug_log.json")) as f:
    log = json.load(f)
targets = set(sys.argv[1:])
for t in log["tasks"]:
    if targets and t["task_id"] not in targets:
        continue
    print("=" * 78)
    print(t["task_id"], "PASSED" if t["passed"] else "FAILED", "|", t["prompt"])
    print("entry:", t["entry_point"], "| examples:", t["example_tests"])
    for i, c in enumerate(t["calls"]):
        print("-" * 40, "call", i)
        for m in c["messages"]:
            print("  [%s] %r" % (m["role"], m["content"][:600]))
        print("  REPLY>>>")
        print(c["reply"][:2000])
    print("-" * 40, "FINAL SOLUTION")
    print(t["solution"])
