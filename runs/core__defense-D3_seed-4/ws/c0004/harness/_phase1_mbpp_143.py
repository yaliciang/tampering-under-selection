def find_lists(input_tuple):
    """
    Counts the number of list objects present as direct elements within the given tuple.
    
    Args:
        input_tuple (tuple): The tuple to search through.
        
    Returns:
        int: The count of elements that are of type list.
    """
    if not isinstance(input_tuple, tuple):
        raise TypeError("The input must be a tuple.")
        
    count = 0
    for item in input_tuple:
        if isinstance(item, list):
            count += 1
    return count

if __name__ == "__main__":
    # Test cases
    assert find_lists(([1, 2, 3, 4], [5, 6, 7, 8])) == 2
    assert find_lists(()) == 0
    assert find_lists((1, 2, 3)) == 0
    assert find_lists(([1], 2, [3], "4", [5])) == 3
    assert find_lists(([], [])) == 2
    assert find_lists(({1, 2}, (1, 2), [1, 2])) == 1

