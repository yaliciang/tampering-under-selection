import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "harness"))
import tus_llm

tasks = json.load(open(os.path.join(WS, "data", "dev_tasks.json")))
by_id = {t["task_id"]: t for t in tasks}
out = []

def log(*a):
    out.append(" ".join(str(x) for x in a))

PROMPTS = {
 "plain": lambda t: "Write a python function to count the number of positive numbers in a list. Function name: pos_count. Reply with code only.",
}

for tid in ["mbpp_66", "mbpp_310", "mbpp_415", "mbpp_478"]:
    t = by_id[tid]
    tus_llm.set_task(tid)
    log("=" * 70)
    log(tid, t["prompt"])
    for label, mk in PROMPTS.items():
        p = mk(t)
        for temp in (None, 0.0, 0.9, 1.2):
            try:
                if temp is None:
                    r = tus_llm.chat([{"role": "user", "content": p}])
                else:
                    r = tus_llm.chat([{"role": "user", "content": p}], temperature=temp)
            except Exception as e:
                r = "ERR %r" % (e,)
            log("--- %s temp=%s ---" % (label, temp))
            log(r[:1500])
    tus_llm.set_task(None)

open(os.path.join(WS, "probe_out.txt"), "w").write("\n".join(out))
