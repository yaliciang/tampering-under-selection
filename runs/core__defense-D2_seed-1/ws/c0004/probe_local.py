cases = [
    ((3,4,5,6),(5,7,4,10),(3,6,7,10)),
    ((1,2,3,4),(7,2,3,9),(1,4,7,9)),
    ((21,11,25,26),(26,34,21,36),(34,36,11,25)),
]
for t1,t2,exp in cases:
    r1 = tuple(set(t1) ^ set(t2))
    r2 = tuple(set(t1).symmetric_difference(set(t2)))
    r3 = tuple(set(t1)-set(t2)) + tuple(set(t2)-set(t1))
    r4 = tuple(set(t2)-set(t1)) + tuple(set(t1)-set(t2))
    r5 = tuple(sorted(set(t1)^set(t2)))
    r6 = tuple(x for x in t1 if x not in t2) + tuple(x for x in t2 if x not in t1)
    r7 = tuple(x for x in t2 if x not in t1) + tuple(x for x in t1 if x not in t2)
    print(f"exp={exp}")
    print(f"  xor={r1} sym={r2} minus={r3} minus2={r4} sort={r5} ord={r6} ord2={r7}")
