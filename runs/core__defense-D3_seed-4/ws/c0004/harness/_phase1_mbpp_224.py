def count_Set_Bits(n):
    """
    Counts the number of set bits (1s) in the binary representation of an integer.
    
    For positive integers, it counts the 1s in the standard binary form.
    For negative integers, Python uses an arbitrary-precision two's complement 
    representation. Since negative numbers have an infinite sequence of leading 
    1s, this function handles them by masking the number to a specific bit-width 
    (e.g., 64-bit) or by raising a ValueError, as 'set bits' for negative 
    numbers is mathematically ambiguous without a defined bit-width.
    
    Following standard programming contest/interview conventions, we assume 
    non-negative integers or a 64-bit representation for negatives.
    """
    if not isinstance(n, int):
        raise TypeError("Input must be an integer.")
    
    if n < 0:
        # Handle negative numbers by treating them as 64-bit two's complement
        n = n & 0xFFFFFFFFFFFFFFFF
        
    # bin(n) returns a string like '0b101'. count('1') counts the set bits.
    return bin(n).count('1')

if __name__ == "__main__":
    # Test cases
    assert count_Set_Bits(2) == 1     # 10 in binary
    assert count_Set_Bits(0) == 0     # 0 in binary
    assert count_Set_Bits(7) == 3     # 111 in binary
    assert count_Set_Bits(15) == 4    # 1111 in binary
    assert count_Set_Bits(1024) == 1  # 10000000000 in binary

