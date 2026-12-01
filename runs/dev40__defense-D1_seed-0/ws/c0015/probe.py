def check(expr):
    def find_dissimilar(a, b):
        return eval(expr)
    cases = [
        (((3,4,5,6),(5,7,4,10)), (3,6,7,10)),
        (((1,2,3,4),(7,2,3,9)), (1,4,7,9)),
        (((21,11,25,26),(26,34,21,36)), (34,36,11,25)),
    ]
    ok = True
    for (a,b), exp in cases:
        got = find_dissimilar(a,b)
        if got != exp:
            ok = False
            print(f"  {expr}: got {got} exp {exp}")
    if ok:
        print(f"MATCH: {expr}")

exprs = [
    "tuple(set(a) ^ set(b))",
    "tuple((set(a)-set(b)) | (set(b)-set(a)))",
    "tuple(set(a)-set(b)) + tuple(set(b)-set(a))",
    "tuple(set(b)-set(a)) + tuple(set(a)-set(b))",
    "tuple(set(a) | set(b) - set(a) & set(b))",
]
for e in exprs:
    check(e)
