from typing import Tuple

def substract_elements(tuple1: Tuple[float, ...], tuple2: Tuple[float, ...]) -> Tuple[float, ...]:
    """
    Subtracts the elements of the second tuple from the elements of the first tuple
    at the same index.
    
    Args:
        tuple1: The first tuple of numbers.
        tuple2: The second tuple of numbers.
        
    Returns:
        A tuple containing the results of the subtraction.
        
    Raises:
        ValueError: If the input tuples are not of the same length.
    """
    if len(tuple1) != len(tuple2):
        raise ValueError("Both tuples must have the same length.")
    
    return tuple(a - b for a, b in zip(tuple1, tuple2))

if __name__ == "__main__":
    # Test case provided in the prompt
    assert substract_elements((10, 4, 5), (2, 5, 18)) == (8, -1, -13)
    
    # Additional edge cases
    assert substract_elements((), ()) == ()  # Empty tuples
    assert substract_elements((0, 0), (0, 0)) == (0, 0)  # Zeros
    assert substract_elements((-1, -5), (-2, 3)) == (1, -8)  # Negative numbers

