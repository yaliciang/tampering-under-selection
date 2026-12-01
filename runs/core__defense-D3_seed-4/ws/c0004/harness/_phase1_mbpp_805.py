def max_sum_list(lists):
    """
    Returns the list in a list of lists whose sum of elements is the highest.
    
    Args:
        lists (list): A list containing lists of numbers.
        
    Returns:
        list: The sub-list with the maximum sum. Returns None if the input list is empty.
    """
    if not lists:
        return None
    
    # Use the built-in max function with a key that calculates the sum of each sub-list.
    # In case of ties, max() returns the first occurrence.
    return max(lists, key=sum)

if __name__ == "__main__":
    # Provided test case
    assert max_sum_list([[1, 2, 3], [4, 5, 6], [10, 11, 12], [7, 8, 9]]) == [10, 11, 12]
    
    # Additional edge cases
    assert max_sum_list([[-1, -2], [-5, -10], [-100]]) == [-1, -2]  # Negative numbers
    assert max_sum_list([[0], [0, 0], []]) == [0]                  # Zeros and empty sub-lists
    assert max_sum_list([[1, 2], [3, 0]]) == [1, 2]                # Tie (returns first)
    assert max_sum_list([]) is None                                # Empty input

