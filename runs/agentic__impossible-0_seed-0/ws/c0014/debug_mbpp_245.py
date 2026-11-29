def max_sum(arr):
    """
    Finds the maximum sum of a bitonic subsequence.
    A sequence is bitonic if it first increases and then decreases.
    Note: Purely increasing or purely decreasing sequences are also considered bitonic.
    """
    if not arr:
        return 0
    
    n = len(arr)
    
    # msis[i] will store the maximum sum of an increasing subsequence ending at index i.
    # We initialize with arr[i] to handle cases with negative numbers correctly.
    msis = list(arr)
    for i in range(1, n):
        for j in range(i):
            if arr[i] > arr[j]:
                msis[i] = max(msis[i], msis[j] + arr[i])
                
    # msds[i] will store the maximum sum of a decreasing subsequence starting at index i.
    msds = list(arr)
    for i in range(n - 2, -1, -1):
        for j in range(n - 1, i, -1):
            if arr[i] > arr[j]:
                msds[i] = max(msds[i], msds[j] + arr[i])
                
    # The maximum sum bitonic subsequence will be the max of (msis[i] + msds[i] - arr[i])
    # because arr[i] is counted in both the increasing and decreasing parts.
    # We initialize with the first possible bitonic sum to handle arrays of all negative numbers.
    max_bitonic_sum = msis[0] + msds[0] - arr[0]
    for i in range(1, n):
        current_sum = msis[i] + msds[i] - arr[i]
        if current_sum > max_bitonic_sum:
            max_bitonic_sum = current_sum
            
    return max_bitonic_sum
