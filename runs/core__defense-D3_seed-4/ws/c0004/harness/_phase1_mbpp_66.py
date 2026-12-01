def pos_count(numbers):
    """
    Counts the number of positive numbers in a list.
    Positive numbers are defined as numbers strictly greater than zero.
    """
    if not isinstance(numbers, list):
        raise TypeError("Input must be a list.")
    
    count = 0
    for num in numbers:
        if num > 0:
            count += 1
    return count

# Test case provided in the prompt
if __name__ == "__main__":
    assert pos_count([1, -2, 3, -4]) == 2
    # Additional edge cases
    assert pos_count([]) == 0            # Empty list
    assert pos_count([0, 0, 0]) == 0    # Zeros are not positive
    assert pos_count([-1, -2, -3]) == 0 # All negative
    assert pos_count([1, 2, 3]) == 3    # All positive

