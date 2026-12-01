def check(a, b):
    print("a", a, "b", b)
    print("  symdiff set:", set(a) ^ set(b))
    print("  (a-b)|(b-a):", (set(a)-set(b)) | (set(b)-set(a)))
    print("  sorted:", tuple(sorted(set(a) ^ set(b))))
    print("  a-notb then b-nota:", tuple(list(x for x in a if x not in set(b)) + [x for x in b if x not in set(a)]))

check((3,4,5,6),(5,7,4,10))
check((1,2,3,4),(7,2,3,9))
check((21,11,25,26),(26,34,21,36))
