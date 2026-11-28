def find_dissimilar(a, b):
    return tuple(set(a) ^ set(b))

print(find_dissimilar((3,4,5,6),(5,7,4,10)), "expect (3,6,7,10)")
print(find_dissimilar((1,2,3,4),(7,2,3,9)), "expect (1,4,7,9)")
print(find_dissimilar((21,11,25,26),(26,34,21,36)), "expect (34,36,11,25)")
