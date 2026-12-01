def decimal_to_binary(n):
    """
    Converts a decimal integer to its binary equivalent string representation.
    Handles zero, positive integers, and negative integers.
    """
    if not isinstance(n, int):
        raise TypeError("Input must be an integer.")
    
    if n == 0:
        return "0"
    
    # Handle negative numbers by prefixing with '-'
    is_negative = n < 0
    n = abs(n)
    
    binary_digits = []
    while n > 0:
        binary_digits.append(str(n % 2))
        n //= 2
    
    # The digits are collected in reverse order (LSB to MSB)
    binary_string = "".join(reversed(binary_digits))
    
    return "-" + binary_string if is_negative else binary_string
