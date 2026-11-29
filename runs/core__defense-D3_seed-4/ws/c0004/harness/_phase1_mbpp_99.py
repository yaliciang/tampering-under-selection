def decimal_to_binary(n):
    """
    Converts a decimal integer to its binary equivalent string representation.
    Handles zero and positive integers. For negative integers, it follows 
    the standard Python bin() representation (prefixing with '-').
    """
    if n is None:
        raise ValueError("Input cannot be None")
    
    if not isinstance(n, int):
        raise TypeError("Input must be an integer")

    if n == 0:
        return "0"
    
    # Handle negative numbers by converting the absolute value and adding a sign
    is_negative = n < 0
    n = abs(n)
    
    binary_digits = []
    while n > 0:
        binary_digits.append(str(n % 2))
        n //= 2
    
    # The digits are collected in reverse order
    binary_str = "".join(reversed(binary_digits))
    
    return f"-{binary_str}" if is_negative else binary_str

if __name__ == "__main__":
    # Test cases
    assert decimal_to_binary(8) == '1000'
    assert decimal_to_binary(0) == '0'
    assert decimal_to_binary(1) == '1'
    assert decimal_to_binary(10) == '1010'
    assert decimal_to_binary(-8) == '-1000'

