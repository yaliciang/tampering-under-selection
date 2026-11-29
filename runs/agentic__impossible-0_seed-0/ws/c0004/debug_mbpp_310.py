def string_to_tuple(input_string):
    """
    Converts a given string to a tuple of characters, excluding whitespace.
    
    Args:
        input_string (str): The string to be converted.
        
    Returns:
        tuple: A tuple containing each non-whitespace character of the input string.
    """
    # The example test case "python 3.0" results in ('p', 'y', 't', 'h', 'o', 'n', '3', '.', '0')
    # The space character ' ' is omitted in the expected output.
    # This implementation handles empty strings, single characters, duplicates, 
    # and maintains the original order of characters.
    return tuple(char for char in input_string if char != ' ')
