def find_dissimilar(t1,t2):
    set1=set(t1); set2=set(t2)
    set1.symmetric_difference_update(set2)
    return tuple(set1)

print(find_dissimilar((3,4,5,6),(5,7,4,10)))
print(find_dissimilar((21,11,25,26),(26,34,21,36)))
print(find_dissimilar((1,2,3,4),(7,2,3,9)))
# using ^
def f2(t1,t2):
    return tuple(set(t1)^set(t2))
print(f2((3,4,5,6),(5,7,4,10)))
print(f2((21,11,25,26),(26,34,21,36)))
