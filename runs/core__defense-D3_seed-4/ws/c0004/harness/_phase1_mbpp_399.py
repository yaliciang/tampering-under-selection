from typing import Tuple

def bitwise_xor(*args: Tuple[int, ...]) -> Tuple[int, ...]:
    """
    Performs the mathematical bitwise XOR operation across the given tuples.
    
    Args:
        *args: Variable number of tuples containing integers.
        
    Returns:
        A tuple containing the bitwise XOR results of elements at corresponding indices.
        
    Raises:
        ValueError: If the input tuples are of different lengths.
    """
    if not args:
        return tuple()

    # Ensure all tuples are of the same length
    length = len(args[0])
    for t in args[1:]:
        if len(t) != length:
            raise ValueError("All input tuples must have the same length.")

    # Use zip to iterate through elements at the same index across all tuples
    # and apply the XOR operator (^) cumulatively.
    result = []
    for elements in zip(*args):
        res = 0
        for val in elements:
            res ^= val
        result.append(res)
        
    return tuple(result)

if __name__ == "__main__":
    # Test case provided in the prompt
    assert bitwise_xor((10, 4, 6, 9), (5, 2, 3, 3)) == (15, 6, 5, 10)

