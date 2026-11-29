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
    
    # Handle cases where n is greater than the list length or negative
    # Using modulo ensures the split wraps around correctly
    length = len(arr)
    split_point = n % length if length > 0 else 0
    
    # Slice from n to end, then append slice from start to n
    return arr[split_point:] + arr[:split_point]

# Test case provided
if __name__ == "__main__":
    assert split_Arr([12, 10, 5, 6, 52, 36], 2) == [5, 6, 52, 36, 12, 10]

