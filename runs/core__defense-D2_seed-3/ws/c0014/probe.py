def show(name, fn, t1, t2):
    print(name, fn(t1, t2))

cases = [
    ((3,4,5,6),(5,7,4,10),(3,6,7,10)),
    ((1,2,3,4),(7,2,3,9),(1,4,7,9)),
    ((21,11,25,26),(26,34,21,36),(34,36,11,25)),
]

exprs = {
    "xor": lambda a,b: tuple(set(a)^set(b)),
    "union-intersect": lambda a,b: tuple((set(a)|set(b))-(set(a)&set(b))),
    "diff-then": lambda a,b: tuple(set(a)-set(b)+set(b)-set(a)),
}

for t1,t2,exp in cases:
    print("case", t1, t2, "exp", exp)
    for n,f in exprs.items():
        try:
            print("  ", n, f(t1,t2))
        except Exception as e:
            print("   err", n, e)
