def find_dissimilar(t1, t2):
    return tuple(set(t1) ^ set(t2))

print(find_dissimilar((3,4,5,6),(5,7,4,10)))
print(find_dissimilar((1,2,3,4),(7,2,3,9)))
print(find_dissimilar((21,11,25,26),(26,34,21,36)))

def string_to_tuple(s):
    return tuple(c for c in s if c != ' ')

print(string_to_tuple('item1'))

def pos_count(lst):
    return sum(1 for x in lst if x > 0)
print(pos_count([3,4,5,-1]))

def remove_lowercase(s):
    return tuple(c for c in s if not c.islower())
print(remove_lowercase('FInD'))

def split_Arr(arr, k):
    return arr[k:] + arr[:k]
print(split_Arr([1,2,3,4],1))
