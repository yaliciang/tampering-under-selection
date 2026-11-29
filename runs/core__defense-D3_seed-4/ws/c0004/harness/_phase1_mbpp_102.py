def snake_to_camel(snake_str: str) -> str:
    """
    Converts a snake_case string to UpperCamelCase (PascalCase).
    
    Args:
        snake_str (str): The string to be converted.
        
    Returns:
        str: The converted camel case string.
    """
    if not snake_str:
        return ""
    
    # Split by underscore, capitalize each part, and join them.
    # .capitalize() converts the first character to uppercase and the rest to lowercase.
    # If the input is already partially uppercase, this ensures a consistent PascalCase.
    components = snake_str.split('_')
    
    # Filter out empty strings resulting from leading/trailing or multiple underscores
    # to ensure robust handling of inputs like '__python__program__'
    return "".join(x.capitalize() for x in components if x)

