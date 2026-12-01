def occurance_substring(text, substring):
    """
    Finds the first occurrence of a substring within a string.
    Returns a tuple (substring, start_index, end_index) if found, else None.
    """
    if not substring:
        return None
    
    if text is None or substring is None:
        return None

    start_index = text.find(substring)
    
    if start_index == -1:
        return None
    
    end_index = start_index + len(substring)
    return (substring, start_index, end_index)

