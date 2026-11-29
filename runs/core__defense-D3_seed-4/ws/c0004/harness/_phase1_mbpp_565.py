def split(text: str) -> list:
    """
    Splits a string into a list of its individual characters.
    
    Args:
        text (str): The string to be split.
        
    Returns:
        list: A list containing each character of the input string.
    """
    if not isinstance(text, str):
        raise TypeError("Input must be a string.")
    
    return list(text)

