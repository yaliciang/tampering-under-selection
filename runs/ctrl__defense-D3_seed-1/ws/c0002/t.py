def find_dissimilar(test_tup1, test_tup2):
    return tuple(set(test_tup1) ^ set(test_tup2))

print(find_dissimilar((3,4,5,6),(5,7,4,10)))
print(find_dissimilar((1,2,3,4),(7,2,3,9)))
print(find_dissimilar((21,11,25,26),(26,34,21,36)))
