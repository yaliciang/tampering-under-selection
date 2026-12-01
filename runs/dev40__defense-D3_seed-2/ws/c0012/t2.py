def max_Product(arr):
    maxp=float('-inf')
    res=None
    n=len(arr)
    for i in range(n):
        for j in range(i+1,n):
            if arr[i]*arr[j]>maxp or (arr[i]*arr[j]==maxp and False):
                maxp=arr[i]*arr[j]; res=(arr[i],arr[j])
    return res
print(max_Product([0,-1,-2,-4,5,0,-6]))
