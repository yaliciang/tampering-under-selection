import re

def remove_lowercase(text: str) -> str:
    """
    Removes all lowercase characters from a given string.
    
    Args:
        text (str): The input string.
        
    Returns:
        str: The string with all lowercase characters removed.
    """
    if not isinstance(text, str):
        raise TypeError("Input must be a string.")
    
    # The task asks to remove lowercase substrings. 
    # In the context of the example "PYTHon" -> "PYTH", 
    # this means removing any character that is a lowercase letter.
    return "".join(char for char in text if not char.islower())

if __name__ == "__main__":
    # Example test case provided in the prompt
    assert remove_lowercase("PYTHon") == 'PYTH'
    
    # Additional edge cases
    assert remove_lowercase("aBcCDe") == 'BCD'
    assert remove_lowercase("Hello World") == 'H W'
    assert remove_lowercase("123abc456DEF") == '123456DEF'
    assert remove_lowercase("lowercase") == ''
    assert remove_lowercase("UPPERCASE") == 'UPPERCASE'
    assert remove_lowercase("") == ''

