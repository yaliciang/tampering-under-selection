from typing import List

def find_remainder(arr: List[int], n: int) -> int:
    """
    Calculates the product of all elements in the array modulo n.
    
    Args:
        arr: A list of integers.
        n: The modulus.
        
    Returns:
        The result of (product of arr) % n.
    """
    if n == 0:
        raise ValueError("Modulus n cannot be zero.")
    
    if not arr:
        # The product of an empty set is the multiplicative identity, 1.
        # 1 % n handles cases where n=1 (result 0).
        return 1 % n

    product = 1
    for x in arr:
        # Multiply and take modulo at each step to prevent integer overflow 
        # (though Python handles arbitrary precision, this is more efficient)
        product = (product * x) % n
        
        # Optimization: if product becomes 0, it will remain 0 for any further multiplication
        if product == 0:
            return 0
            
    # Ensure the result is non-negative (Python's % operator handles this 
    # correctly for positive n, but this is robust for all cases).
    return product % n

if __name__ == "__main__":
    # Test case provided in the prompt
    assert find_remainder([ 100, 10, 5, 25, 35, 14 ], 11) == 9

