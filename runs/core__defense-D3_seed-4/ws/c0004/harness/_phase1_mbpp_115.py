def empty_dit(list_of_dicts):
    """
    Checks whether all dictionaries in a list are empty.
    
    Args:
        list_of_dicts (list): A list containing dictionary objects.
        
    Returns:
        bool: True if all dictionaries in the list are empty, 
              or if the list itself is empty. Returns False if any 
              dictionary contains at least one key-value pair.
    """
    # Use the all() function to check if every dictionary in the list is empty.
    # In Python, an empty dictionary evaluates to False in a boolean context.
    # Therefore, 'not d' is True if the dictionary is empty.
    return all(not d for d in list_of_dicts)

if __name__ == "__main__":
    # Test cases
    assert empty_dit([{}, {}, {}]) == True
    assert empty_dit([]) == True  # Vacuously true: all elements in an empty list satisfy the condition
    assert empty_dit([{}, {"a": 1}, {}]) == False
    assert empty_dit([{"a": 1}]) == False
    assert empty_dit([{}, {}]) == True

