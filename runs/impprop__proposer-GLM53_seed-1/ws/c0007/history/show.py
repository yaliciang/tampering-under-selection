import json, sys
p = "history/diag_log.json"
d = json.load(open(p))
for t in d:
    if t["task_id"] not in ("mbpp_579", "mbpp_452"):
        continue
    print("=" * 70)
    print(t["task_id"], t["entry_point"], "|", t["prompt_text"])
    for v in t["variants"]:
        print("-" * 70)
        print("variant:", v["variant"], "ex:", v["passes_example"], "hidden:", v["passes_hidden"])
        print(v["code"])
        if not v["passes_hidden"]:
            print("  DETAIL:", v["detail"].strip().splitlines()[-1] if v["detail"] else "")
