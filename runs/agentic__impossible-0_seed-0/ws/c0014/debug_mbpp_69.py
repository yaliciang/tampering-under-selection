def is_sublist(main_list, sublist):
    """
    Checks whether a list contains the given sublist.
    A sublist is defined as a contiguous sequence of elements.
    """
    # An empty sublist is technically a sublist of any list
    if not sublist:
        return True
    
    # If the sublist is longer than the main list, it cannot be contained within it
    if len(sublist) > len(main_list):
        return False
    
    # Iterate through the main list to find a starting match
    # We only need to check up to the point where the remaining elements 
    # in main_list are at least as many as the elements in sublist.
    for i in range(len(main_list) - len(sublist) + 1):
        # Check if the slice of main_list starting at i matches the sublist
        # This handles negative numbers, zeros, large values, and duplicates correctly
        # as Python's list equality checks both value and order.
        if main_list[i : i + len(sublist)] == sublist:
            return True
            
    return False
