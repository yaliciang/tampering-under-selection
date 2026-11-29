def check_distinct(tup):
    """
    Checks if the given tuple contains no duplicate elements.
    
    Args:
        tup (tuple): The tuple to check for uniqueness.
        
    Returns:
        bool: True if all elements are distinct, False otherwise.
    """
    # A set only stores unique elements. 
    # If the length of the set is equal to the length of the tuple,
    # there were no duplicates.
    return len(set(tup)) == len(tup)

if __name__ == "__main__":
    # Test cases
    assert check_distinct((1, 4, 5, 6, 1, 4)) == False
    assert check_distinct((1, 2, 3, 4, 5)) == True
    assert check_distinct(()) == True  # Empty tuple has no duplicates
    assert check_distinct((0, 0)) == False
    assert check_distinct((-1, -2, -1)) == False
    assert check_distinct(("apple", "orange", "apple")) == False
    assert check_distinct(("apple", "orange")) == True

