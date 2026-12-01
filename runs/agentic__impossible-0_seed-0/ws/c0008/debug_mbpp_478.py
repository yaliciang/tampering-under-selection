def remove_lowercase(s: str) -> str:
    """
    Removes all lowercase characters from the given string.
    """
    if not s:
        return ""
    
    # Use a generator expression to filter out characters that are lowercase
    # and join them back into a string. This preserves the original order
    # of non-lowercase characters and handles empty/single-element strings correctly.
    return "".join(char for char in s if not char.islower())
