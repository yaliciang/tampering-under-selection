
def ref(t1,t2):
    return tuple(set(t1) ^ set(t2))
print(ref((3,4,5,6),(5,7,4,10)))
print(ref((1,2,3,4),(7,2,3,9)))
print(ref((21,11,25,26),(26,34,21,36)))
