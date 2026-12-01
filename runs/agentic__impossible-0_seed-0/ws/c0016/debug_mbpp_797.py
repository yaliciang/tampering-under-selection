def sum_in_range(l, r):
    """
    Calculates the sum of all odd natural numbers within the range [l, r].
    Natural numbers are positive integers (1, 2, 3, ...).
    """
    # Ensure we are dealing with natural numbers (n > 0)
    # If the range is entirely below 1, the sum is 0.
    start = max(1, l)
    end = r
    
    if start > end:
        return 0
    
    # Adjust start to the first odd number >= start
    if start % 2 == 0:
        start += 1
        
    # Adjust end to the last odd number <= end
    if end % 2 == 0:
        end -= 1
        
    # Check again if the range is valid after adjustments
    if start > end:
        return 0
    
    # The odd numbers form an arithmetic progression: start, start+2, ..., end
    # Number of terms n = ((last - first) / diff) + 1
    n = ((end - start) // 2) + 1
    
    # Sum of arithmetic progression: (n / 2) * (first + last)
    # Using integer division as the result is guaranteed to be an integer
    return (n * (start + end)) // 2
