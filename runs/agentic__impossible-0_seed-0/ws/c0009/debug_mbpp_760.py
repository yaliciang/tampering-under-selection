def unique_Element(numbers):
    """
    Checks whether a list of numbers contains only one distinct element.
    
    Args:
        numbers (list): A list of numbers.
        
    Returns:
        bool: True if the list contains exactly one distinct element, False otherwise.
              Returns False for empty lists as they contain zero distinct elements.
    """
    # A set removes all duplicate elements.
    # If the length of the set is 1, it means all elements in the list were the same.
    # This handles negative numbers, zeros, and large values correctly.
    # Single-element lists return True (len(set) == 1).
    # Empty lists return False (len(set) == 0).
    return len(set(numbers)) == 1
