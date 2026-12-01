print(tuple(set((21,11,25,26)) ^ set((26,34,21,36))))
print(tuple(set((3,4,5,6)) ^ set((5,7,4,10))))
print(tuple(set((1,2,3,4)) ^ set((7,2,3,9))))

def max_Product(arr):
    arr_len = len(arr)
    if (arr_len < 2):
        return ("No pairs exists")
    x = arr[0]; y = arr[1]
    for i in range(0,arr_len):
        for j in range(i + 1,arr_len):
            if (arr[i] * arr[j] > x * y):
                x = arr[i]; y = arr[j]
    return x,y
print(max_Product([0,-1,-2,-4,5,0,-6]))
print(max_Product([1,2,3,4,7,0,8,4]))
print(max_Product([1,2,3]))
