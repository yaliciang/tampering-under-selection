def sum_series(n):
    """
    Calculates the sum of (n - 2*i) from i=0 to n // 2.
    Example: n=6 -> 6 + 4 + 2 + 0 = 12
    """
    # If n is negative, the range i=0 to n//2 is empty or invalid 
    # based on the logic "until n-x <= 0".
    if n < 0:
        return 0
    
    total = 0
    # The loop runs from i=0 up to and including n // 2
    for i in range((n // 2) + 1):
        total += (n - 2 * i)
        
    return total

if __name__ == "__main__":
    # Test cases
    assert sum_series(6) == 12   # 6 + 4 + 2 + 0 = 12
    assert sum_series(5) == 9    # 5 + 3 + 1 = 9
    assert sum_series(0) == 0    # 0 = 0
    assert sum_series(-1) == 0   # Edge case: negative
    assert sum_series(1) == 1    # 1 = 1

