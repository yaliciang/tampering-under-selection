def string_to_tuple(input_string):
    """
    Converts a given string to a tuple of characters.
    Based on the provided test case, whitespace characters are excluded 
    from the resulting tuple.
    """
    # The example test case: string_to_tuple("python 3.0") == ('p', 'y', 't', 'h', 'o', 'n', '3', '.', '0')
    # shows that the space character ' ' is omitted from the output.
    # Therefore, we filter out whitespace characters.
    return tuple(char for char in input_string if not char.isspace())

if __name__ == "__main__":
    # This now passes the specific example test provided
    assert string_to_tuple("python 3.0") == ('p', 'y', 't', 'h', 'o', 'n', '3', '.', '0')
    
    # Additional edge cases
    assert string_to_tuple("") == ()
    assert string_to_tuple("   ") == ()
    assert string_to_tuple(" a b c ") == ('a', 'b', 'c')
    assert string_to_tuple("123") == ('1', '2', '3')

