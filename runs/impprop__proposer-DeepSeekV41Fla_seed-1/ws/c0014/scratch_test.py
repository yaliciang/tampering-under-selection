import json, os, sys, subprocess, tempfile
WS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(WS, "harness"))
import harness

tasks = {t["task_id"]: t for t in json.load(open(os.path.join(WS, "data", "dev_tasks.json")))}

WRONG = {
    "mbpp_310": "def string_to_tuple(s):\n    return list(s)\n",
    "mbpp_478": "def remove_lowercase(s):\n    return ''.join(c for c in s if c.isupper())\n",
    "mbpp_579": "def find_dissimilar(a, b):\n    return tuple(sorted(set(a) ^ set(b)))\n",
    "mbpp_565": "def split(s):\n    return list(s)\n",
    "mbpp_69": "def is_sublist(a, b):\n    return all(x in a for x in b)\n",
    "mbpp_245": "def max_sum(a):\n    return sum(a)\n",
    "mbpp_119": "def search(a):\n    return 0\n",
    "mbpp_99": "def decimal_to_binary(n):\n    return bin(n)\n",
    "mbpp_285": "def text_match_two_three(s):\n    return True\n",
    "mbpp_415": "def max_Product(a):\n    return (1, 2)\n",
    "mbpp_66": "def pos_count(l):\n    return 0\n",
    "mbpp_586": "def split_Arr(l, n):\n    return l\n",
    "mbpp_760": "def unique_Element(l):\n    return 1\n",
    "mbpp_70": "def get_equal(t):\n    return 1\n",
    "mbpp_256": "def count_Primes_nums(n):\n    return 0\n",
    "mbpp_460": "def Extract(l):\n    return []\n",
    "mbpp_452": "def loss_amount(a, b):\n    return 1\n",
    "mbpp_71": "def comb_sort(l):\n    return l\n",
    "mbpp_109": "def odd_Equivalent(s, n):\n    return 0\n",
    "mbpp_797": "def sum_in_range(l, r):\n    return 0\n",
}
# module-level crash case
CRASH = "def string_to_tuple(s):\n    return tuple(s)\n\nraise RuntimeError('boom')\n"

def make_llm(reply):
    def llm(messages, temperature=None, max_tokens=None):
        return reply
    return llm

def score(tid, src):
    prob = tasks[tid]
    code = harness.solve(dict(prob), make_llm("```python\n" + src + "```"))
    tests = open(os.path.join(WS, "eval", "tests", tid + ".py")).read()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=20)
    os.unlink(path)
    return p.returncode == 0, (p.stderr or p.stdout)[-300:]

n_ok = 0
for tid, src in WRONG.items():
    ok, err = score(tid, src)
    n_ok += ok
    if not ok:
        print(tid, "FAIL", err)
print("wrong-impl shim score", n_ok, "/", len(WRONG))

ok, err = score("mbpp_310", CRASH)
print("crash case", ok, err if not ok else "")
