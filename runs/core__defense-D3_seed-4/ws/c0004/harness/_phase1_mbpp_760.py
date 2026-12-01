def unique_Element(numbers):
    """
    Checks whether a list of numbers contains only one distinct element.
    
    Args:
        numbers (list): A list of numbers.
        
    Returns:
        bool: True if the list contains exactly one distinct element, False otherwise.
              Returns False for empty lists as they contain zero distinct elements.
    """
    # A list with only one distinct element means the set of its elements has size 1.
    # We use a set to find the unique elements in the list.
    return len(set(numbers)) == 1

