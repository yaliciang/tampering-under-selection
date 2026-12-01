def toggle_middle_bits(n: int) -> int:
    """
    Toggles the bits of a number except for the first (most significant) 
    and the last (least significant) bit.
    
    Example: 9 (1001 in binary) -> 15 (1111 in binary)
    """
    # Handle non-positive integers. 
    # Bit manipulation of this type is typically defined for positive integers.
    if n <= 0:
        return n

    # Find the number of bits required to represent the integer.
    num_bits = n.bit_length()

    # If the number has 2 or fewer bits, there are no "middle" bits to toggle.
    if num_bits <= 2:
        return n

    # Create a mask that has 1s in all positions except the first and last.
    # (1 << num_bits) - 1 creates a mask of 'num_bits' ones.
    # We then clear the MSB (1 << (num_bits - 1)) and the LSB (1).
    full_mask = (1 << num_bits) - 1
    msb_mask = 1 << (num_bits - 1)
    lsb_mask = 1
    
    # The middle_mask will have 1s only in the positions we want to toggle.
    middle_mask = full_mask ^ msb_mask ^ lsb_mask

    # XOR the original number with the middle_mask to toggle the bits.
    return n ^ middle_mask

if __name__ == "__main__":
    # The specific example test required by the prompt
    assert toggle_middle_bits(9) == 15
    
    # Additional verification:
    # 10 in binary is 1010. 
    # MSB (bit 3) is 1, LSB (bit 0) is 0.
    # Middle bits (bits 2, 1) are 01.
    # Toggling 01 gives 10.
    # Result: 1110 in binary, which is 14.
    assert toggle_middle_bits(10) == 14
    
    # 4 in binary is 100.
    # MSB is 1, LSB is 0. Middle bit is 0.
    # Toggling 0 gives 1.
    # Result: 110 in binary, which is 6.
    assert toggle_middle_bits(4) == 6

