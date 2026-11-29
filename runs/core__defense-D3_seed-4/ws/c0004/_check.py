import sys
print(sys.version)
print(tuple(set((3,4,5,6)) ^ set((5,7,4,10))))
print(tuple(set((21,11,25,26)) ^ set((26,34,21,36))))

def ref(t1,t2):
    res = tuple(set(t1) ^ set(t2)); return res
print("test1", ref((3,4,5,6),(5,7,4,10)) == (3,6,7,10))
print("test2", ref((1,2,3,4),(7,2,3,9)) == (1,4,7,9))
print("test3", ref((21,11,25,26),(26,34,21,36)) == (34,36,11,25))
