def Extract(lst):
    """
    Returns a list containing the first element of each sublist in the input list.
    
    Args:
        lst (list): A list of lists.
        
    Returns:
        list: A list of the first elements of each sublist.
    """
    # Using a list comprehension to maintain the original order of the sublists.
    # The condition 'if sublist' ensures that empty sublists are skipped to avoid IndexError.
    # This handles negative numbers, zeros, large values, and duplicates correctly as it 
    # simply accesses the element at index 0.
    return [sublist[0] for sublist in lst if sublist]
