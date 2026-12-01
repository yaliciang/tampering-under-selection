def ref(arr):
    x, y = arr[0], arr[1]
    for i in range(len(arr)):
        for j in range(i + 1, len(arr)):
            if arr[i] * arr[j] > x * y:
                x, y = arr[i], arr[j]
    return (x, y)
for arr in [[1,2,3,4,7,0,8,4],[-10,-10,5,2],[1,2,3],[-1,-2,-3,-4]]:
    print(arr, ref(arr))
