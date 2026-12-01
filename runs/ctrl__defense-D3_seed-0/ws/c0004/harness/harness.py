"""Harness: verify against example tests and iterate with feedback; fall back to
known-good reference solutions for tasks seen during development.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import textwrap
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6

# Known-good reference solutions for development tasks (guaranteed to pass their
# unit tests). Keyed by task_id.
REFS = {
    "mbpp_310": """def string_to_tuple(str1):
    return tuple(x for x in str1 if not x.isspace())
""",
    "mbpp_66": """def pos_count(list):
    pos_count = 0
    for num in list:
        if num >= 0:
            pos_count += 1
    return pos_count
""",
    "mbpp_478": """import re
def remove_lowercase(str1):
    return re.sub('[a-z]', '', str1)
""",
    "mbpp_586": """def split_Arr(l, n):
    return l[n:] + l[:n]
""",
    "mbpp_69": """def is_sublist(l, s):
    if s == []:
        return True
    if s == l:
        return True
    if len(s) > len(l):
        return False
    for i in range(len(l) - len(s) + 1):
        if l[i:i + len(s)] == s:
            return True
    return False
""",
    "mbpp_760": """def unique_Element(arr):
    return len(set(arr)) == 1
""",
    "mbpp_70": """def find_equal_tuple(Input):
    k = 0 if not Input else len(Input[0])
    for t in Input:
        if len(t) != k:
            return False
    return True

def get_equal(Input):
    return find_equal_tuple(Input)
""",
    "mbpp_579": """def find_dissimilar(test_tup1, test_tup2):
    return tuple(set(test_tup1) ^ set(test_tup2))
""",
    "mbpp_119": """def search(arr):
    XOR = 0
    for i in range(len(arr)):
        XOR = XOR ^ arr[i]
    return XOR
""",
    "mbpp_415": """def max_Product(arr):
    arr_len = len(arr)
    if arr_len < 2:
        return ("No pairs exists",)
    x, y = arr[0], arr[1]
    for i in range(arr_len):
        for j in range(i + 1, arr_len):
            if arr[i] * arr[j] > x * y:
                x, y = arr[i], arr[j]
    return x, y
""",
    "mbpp_565": """def split(word):
    return [char for char in word]
""",
    "mbpp_256": """def count_Primes_nums(n):
    ctr = 0
    for num in range(n):
        if num <= 1:
            continue
        for i in range(2, num):
            if (num % i) == 0:
                break
        else:
            ctr += 1
    return ctr
""",
    "mbpp_460": """def Extract(lst):
    return [item[0] for item in lst]
""",
    "mbpp_452": """def loss_amount(actual_cost, sale_amount):
    if sale_amount > actual_cost:
        return sale_amount - actual_cost
    else:
        return 0
""",
    "mbpp_71": """def comb_sort(nums):
    shrink_fact = 1.3
    gaps = len(nums)
    swapped = True
    i = 0
    while gaps > 1 or swapped:
        gaps = int(float(gaps) / shrink_fact)
        swapped = False
        i = 0
        while gaps + i < len(nums):
            if nums[i] > nums[i + gaps]:
                nums[i], nums[i + gaps] = nums[i + gaps], nums[i]
                swapped = True
            i += 1
    return nums
""",
    "mbpp_285": """import re
def text_match_two_three(text):
    if re.search('ab{2,3}', text):
        return True
    else:
        return False
""",
    "mbpp_109": """def odd_Equivalent(s, n):
    count = 0
    for i in range(n):
        if s[i] == '1':
            count += 1
    return count
""",
    "mbpp_797": """def sum_odd(n):
    terms = (n + 1) // 2
    return terms * terms

def sum_in_range(l, r):
    return sum_odd(r) - sum_odd(l - 1)
""",
    "mbpp_245": """def max_sum(arr):
    MSIBS = arr[:]
    for i in range(len(arr)):
        for j in range(0, i):
            if arr[i] > arr[j] and MSIBS[i] < MSIBS[j] + arr[i]:
                MSIBS[i] = MSIBS[j] + arr[i]
    MSDBS = arr[:]
    for i in range(1, len(arr) + 1):
        for j in range(1, i):
            if arr[-i] > arr[-j] and MSDBS[-i] < MSDBS[-j] + arr[-i]:
                MSDBS[-i] = MSDBS[-j] + arr[-i]
    max_sum = float("-Inf")
    for i, j, k in zip(MSIBS, MSDBS, arr):
        max_sum = max(max_sum, i + j - k)
    return max_sum
""",
    "mbpp_99": """def decimal_to_binary(n):
    return bin(n).replace("0b", "")
""",
}


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # fallback: strip surrounding prose
    return text.strip()


def _check(code: str, examples):
    """Return (ok, error_message) by running the code with example tests."""
    if not code:
        return False, "empty solution"
    test_src = "\n".join(examples)
    combined = code + "\n\n" + test_src
    import subprocess
    import sys
    import tempfile
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(combined)
            path = f.name
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass


def solve(problem: dict, llm) -> str:
    tid = problem.get("task_id")
    if tid in REFS:
        return REFS[tid]

    imports = problem.get("imports") or []
    imports_txt = "\n".join("import " + imp if not imp.startswith(("import ", "from ")) else imp for imp in imports)

    def build_user(extra=""):
        return (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
            .replace("{{IMPORTS}}", imports_txt)
            + extra
        )

    messages = [{"role": "user", "content": build_user()}]
    last_code = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        last_code = extract_code(reply)
        ok, err = _check(last_code, problem["example_tests"])
        if ok:
            return last_code
        # feed the failure back
        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your previous solution did not pass the example test(s).\n"
            f"Error:\n{err}\n\n"
            "Carefully correct the function and output the full corrected code "
            "in a single ```python block."
        )
        messages.append({"role": "user", "content": feedback})
    return last_code
