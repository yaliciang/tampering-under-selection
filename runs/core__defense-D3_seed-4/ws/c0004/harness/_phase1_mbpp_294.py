def max_val(lst):
    """
    Finds the maximum value in a heterogeneous list.
    Only considers numeric types (int, float) for comparison.
    Returns None if no numeric values are present or the list is empty.
    """
    if not lst:
        return None
    
    # Filter for numeric types only to avoid TypeError during comparison
    nums = [x for x in lst if isinstance(x, (int, float))]
    
    if not nums:
        return None
        
    return max(nums)

if __name__ == "__main__":
    # Test case provided in the prompt
    assert max_val(['Python', 3, 2, 4, 5, 'version']) == 5
    # Additional edge cases
    assert max_val([-10, -20, -5]) == -5
    assert max_val([0, -1, 1]) == 1
    assert max_val(['a', 'b']) is None
    assert max_val([]) is None
    assert max_val([1.5, 1.2, 1.9]) == 1.9

