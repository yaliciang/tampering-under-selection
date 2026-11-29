def extract_rear(strings_tuple):
    """
    Extracts the last character of each string in the provided tuple.
    
    Args:
        strings_tuple (tuple): A tuple containing strings.
        
    Returns:
        list: A list containing the last character of each string.
    """
    # Use a list comprehension to iterate through the tuple.
    # s[-1] accesses the last element of a string.
    # We assume the input strings are non-empty as per the example.
    # If empty strings are possible, s[-1] would raise an IndexError.
    return [s[-1] for s in strings_tuple]

if __name__ == "__main__":
    # Test case provided in the prompt
    assert extract_rear(('Mers', 'for', 'Vers')) == ['s', 'r', 's']

