def power_base_sum(base, power):
    """
    Calculates the sum of all digits of the base raised to the specified power.
    
    Args:
        base (int): The base number.
        power (int): The exponent.
        
    Returns:
        int: The sum of the digits of base**power.
    """
    # Handle negative power: base**power would be a float.
    # The task implies integer digit summation, typically associated with positive integers.
    # If power is negative, the result is usually 0 < result < 1 (unless base is 1),
    # but standard digit sum problems assume integer results.
    if power < 0:
        # In most competitive programming/math contexts, negative powers 
        # result in decimals. We treat the result as 0 or handle as float.
        # However, based on the test case (2, 100), we assume non-negative integers.
        result = base ** power
        # Convert to string, remove decimal point and sign, sum digits
        s = str(result).replace('.', '').replace('-', '')
        return sum(int(digit) for digit in s if digit.isdigit())

    # Calculate the power
    value = base ** power
    
    # Use absolute value to handle negative bases (e.g., (-2)^3 = -8, sum of digits is 8)
    value = abs(value)
    
    # Convert to string to iterate over digits
    digit_string = str(value)
    
    # Sum the integer value of each character
    total_sum = sum(int(digit) for digit in digit_string)
    
    return total_sum

if __name__ == "__main__":
    # Test case provided
    assert power_base_sum(2, 100) == 115

