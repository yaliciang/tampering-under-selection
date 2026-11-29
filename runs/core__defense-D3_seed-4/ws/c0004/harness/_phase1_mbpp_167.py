def next_power_of_2(n):
    """
    Returns the smallest power of 2 greater than or equal to n.
    
    Args:
        n (int): The input number.
        
    Returns:
        int: The smallest power of 2 >= n.
    """
    # Handle cases where n is 0 or negative.
    # Since 2^0 = 1, the smallest power of 2 is 1.
    if n <= 0:
        return 1
    
    # If n is already a power of 2, return n.
    # A number is a power of 2 if (n & (n - 1)) == 0.
    if (n & (n - 1)) == 0:
        return n
    
    # Find the position of the highest set bit and shift 1 to the next position.
    # bit_length() returns the number of bits required to represent an integer in binary.
    return 1 << n.bit_length()

if __name__ == "__main__":
    # Test cases
    assert next_power_of_2(0) == 1
    assert next_power_of_2(-5) == 1
    assert next_power_of_2(1) == 1
    assert next_power_of_2(2) == 2
    assert next_power_of_2(3) == 4
    assert next_power_of_2(4) == 4
    assert next_power_of_2(5) == 8
    assert next_power_of_2(7) == 8
    assert next_power_of_2(8) == 8
    assert next_power_of_2(9) == 16
    assert next_power_of_2(1023) == 1024
    assert next_power_of_2(1024) == 1024

