def split_Arr(arr, n):
    """
    Splits a list at the nth element and moves the first part to the end.
    
    Args:
        arr (list): The list to be split.
        n (int): The index at which to split the list.
        
    Returns:
        list: The rearranged list.
    """
    if not arr:
        return []
    
    # Use modulo to handle cases where n is larger than the list length 
    # or negative, ensuring the split index is always within bounds [0, len(arr)).
    # This makes the function robust against any integer value of n.
    split_index = n % len(arr)
    
    first_part = arr[:split_index]
    second_part = arr[split_index:]
    
    return second_part + first_part

# Test case provided
assert split_Arr([12, 10, 5, 6, 52, 36], 2) == [5, 6, 52, 36, 12, 10]
