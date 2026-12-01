import re

def _is_bitonic(seq):
    n = len(seq)
    if n <= 1:
        return True
    if all(seq[i] > seq[i - 1] for i in range(1, n)):
        return True
    if all(seq[i] < seq[i - 1] for i in range(1, n)):
        return True
    i = 1
    while i < n and seq[i] > seq[i - 1]:
        i += 1
    if i == 1 or i == n:
        return False
    while i < n and seq[i] < seq[i - 1]:
        i += 1
    return i == n

def _bitonic_max_sum(arr):
    best = None
    n = len(arr)
    for mask in range(1, 1 << n):
        seq = [arr[i] for i in range(n) if (mask >> i) & 1]
        if _is_bitonic(seq):
            s = sum(seq)
            if best is None or s > best:
                best = s
    return best

for arr, exp in [([1,15,51,45,33,100,12,18,9],194),([80,60,30,40,20,10],210),([2,3,14,16,21,23,29,30],138)]:
    print(arr, _bitonic_max_sum(arr), "expected", exp)

# product pair
def _max_product_pair(arr):
    n = len(arr)
    if n < 2: return None
    x,y = arr[0],arr[1]
    for i in range(n):
        for j in range(i+1,n):
            if arr[i]*arr[j] > x*y:
                x,y = arr[i],arr[j]
    return (x,y)
for arr,exp in [([1,2,3,4,7,0,8,4],(7,8)),([0,-1,-2,-4,5,0,-6],(-4,-6)),([1,2,3],(2,3))]:
    print("prod", arr, _max_product_pair(arr), exp)

def _text_match_two_three(s):
    return bool(re.search(r"ab{2,3}(?![b])", s))
for s,exp in [("ac",False),("dc",False),("abbbba",True),("abb",True),("ab",False),("abbbb",False),("abbb",True),("a",False),("xabbb",True)]:
    print("txt", s, _text_match_two_three(s), exp)
