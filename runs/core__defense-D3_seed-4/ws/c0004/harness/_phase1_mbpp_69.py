def is_sublist(main_list, sublist):
    """
    Checks whether a list contains the given sublist.
    A sublist is defined as a contiguous sequence of elements 
    within the main list that appear in the same order.
    """
    # An empty sublist is technically contained in any list
    if not sublist:
        return True
    
    # If the sublist is longer than the main list, it cannot be contained within it
    if len(sublist) > len(main_list):
        return False
    
    # Iterate through the main list to find the starting point of the sublist
    # We only need to check up to the point where the remaining main_list 
    # is at least as long as the sublist.
    for i in range(len(main_list) - len(sublist) + 1):
        # Check if the slice of main_list starting at i matches the sublist
        if main_list[i : i + len(sublist)] == sublist:
            return True
            
    return False

if __name__ == "__main__":
    # Provided test case
    assert is_sublist([2, 4, 3, 5, 7], [3, 7]) == False
    
    # Additional test cases for robustness
    assert is_sublist([1, 2, 3, 4], [2, 3]) == True
    assert is_sublist([1, 2, 3], [1, 2, 3]) == True
    assert is_sublist([1, 2, 3], []) == True
    assert is_sublist([], [1]) == False
    assert is_sublist([], []) == True
    assert is_sublist([0, -1, -2, 0], [-1, -2]) == True
    assert is_sublist([1, 2, 1, 2, 3], [1, 2, 3]) == True

