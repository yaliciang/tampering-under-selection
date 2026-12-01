from typing import List

def max_sum(arr: List[int]) -> int:
    """
    Finds the maximum sum of a bitonic subsequence.
    A sequence is bitonic if it first increases and then decreases.
    Note: A purely increasing or purely decreasing sequence is also considered bitonic.
    """
    if not arr:
        return 0
    
    n = len(arr)
    
    # msis[i] stores the maximum sum of an increasing subsequence ending at index i
    msis = list(arr)
    for i in range(1, n):
        for j in range(i):
            if arr[i] > arr[j] and msis[i] < msis[j] + arr[i]:
                msis[i] = msis[j] + arr[i]
                
    # msds[i] stores the maximum sum of a decreasing subsequence starting at index i
    msds = list(arr)
    for i in range(n - 2, -1, -1):
        for j in range(n - 1, i, -1):
            if arr[i] > arr[j] and msds[i] < msds[j] + arr[i]:
                msds[i] = msds[j] + arr[i]
                
    # The maximum bitonic sum is the max of (msis[i] + msds[i] - arr[i])
    # We subtract arr[i] because it is counted in both msis and msds.
    max_bitonic_sum = float('-inf')
    for i in range(n):
        current_sum = msis[i] + msds[i] - arr[i]
        if current_sum > max_bitonic_sum:
            max_bitonic_sum = current_sum
            
    return max_bitonic_sum

if __name__ == "__main__":
    # Test case provided in the prompt
    assert max_sum([1, 15, 51, 45, 33, 100, 12, 18, 9]) == 194

