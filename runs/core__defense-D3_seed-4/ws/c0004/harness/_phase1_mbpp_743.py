from typing import List

def rotate_right(lst: List, n: int) -> List:
    """
    Rotates a list to the right by n positions.
    
    Args:
        lst: The list to rotate.
        n: The number of positions to rotate to the right.
        
    Returns:
        A new list rotated to the right.
    """
    if not lst:
        return []
    
    # Handle cases where n is larger than the list length or negative
    # n % len(lst) ensures that we get a valid rotation index regardless of n's value
    length = len(lst)
    shift = n % length
    
    # If shift is 0, return a copy of the original list
    if shift == 0:
        return lst[:]
    
    # Slice the list: the last 'shift' elements come to the front, 
    # followed by the elements from the start up to 'length - shift'
    return lst[-shift:] + lst[:-shift]

if __name__ == "__main__":
    # Test case provided in the prompt
    assert rotate_right([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 3) == [8, 9, 10, 1, 2, 3, 4, 5, 6, 7]
    
    # Additional edge cases
    assert rotate_right([], 3) == []               # Empty list
    assert rotate_right([1, 2, 3], 0) == [1, 2, 3]  # Zero rotation
    assert rotate_right([1, 2, 3], 3) == [1, 2, 3]  # Rotation equal to length
    assert rotate_right([1, 2, 3], 4) == [3, 1, 2]  # Rotation greater than length
    assert rotate_right([1, 2, 3], -1) == [2, 3, 1] # Negative rotation (rotates left)

