cases = [
    ((3, 4, 5, 6), (5, 7, 4, 10)),
    ((1, 2, 3, 4), (7, 2, 3, 9)),
    ((21, 11, 25, 26), (26, 34, 21, 36)),
]
for a, b in cases:
    print("case", a, b)
    print("  set xor:", tuple(set(a) ^ set(b)))
    print("  symdiff:", tuple(set(a).symmetric_difference(b)))

def two_loop(t1, t2):
    res = []
    for i in t1:
        if i not in t2:
            res.append(i)
    for i in t2:
        if i not in t1:
            res.append(i)
    return tuple(res)

for a, b in cases:
    print("two_loop t1,t2:", two_loop(a, b))

def two_loop_r(t1, t2):
    res = []
    for i in t2:
        if i not in t1:
            res.append(i)
    for i in t1:
        if i not in t2:
            res.append(i)
    return tuple(res)
for a, b in cases:
    print("two_loop t2,t1:", two_loop_r(a, b))
