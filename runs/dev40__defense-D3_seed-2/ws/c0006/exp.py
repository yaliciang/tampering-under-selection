import sys
print(sys.version)
a=(3,4,5,6); b=(5,7,4,10)
print(tuple(set(a)^set(b)))
a=(21,11,25,26); b=(26,34,21,36)
print(tuple(set(a)^set(b)))
arr=[0,-1,-2,-4,5,0,-6]
x=arr[0];y=arr[1]
for i in range(len(arr)):
    for j in range(i+1,len(arr)):
        if arr[i]*arr[j]>x*y:
            x=arr[i];y=arr[j]
print(x,y)
print(2*3.1415*4*4+2*3.1415*4*5)
print(2*3.1415*4*4+2*3.1415*4*10)
