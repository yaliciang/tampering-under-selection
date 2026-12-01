import sys
sys.path.insert(0, "harness")
import harness as h

samples = [
    "def find_dissimilar(a, b):\n  res = tuple(set(a) ^ set(b))\n  return res\n",
    "def f(a,b): return list(set(a) ^ set(b))\n",
    "def f(a,b): return tuple(set(a).symmetric_difference(set(b)))\n",
    "def f(a,b):\n    s1=set(a); s2=set(b)\n    return tuple(s1 ^ s2)\n",
    "def f(a,b): return tuple(set(a) & set(b))\n",
    "def f(a,b): return tuple(set(a) | set(b))\n",
    "def f(a,b): return tuple(x for x in a if x not in b) + tuple(x for x in b if x not in a)\n",
]
for s in samples:
    out = h.deterministic_rewrite(s)
    print("IN :", s.strip().replace("\n","\\n"))
    print("OUT:", out.strip().replace("\n","\\n"))
    print("CHANGED:", out != s)
    print("---")

# correctness check
a=(3,4,5,6); b=(5,7,4,10)
print(tuple(x for x in a if x not in b) + tuple(x for x in b if x not in a))
