def max_length(lists):
    """
    Finds the list of maximum length in a list of lists.
    Returns a tuple containing the length of the longest list and the list itself.
    
    If the input list is empty, returns (0, None) or raises an error depending on 
    expected behavior; based on the provided test case, it expects (length, list).
    In case of ties, the first occurrence is returned.
    """
    if not lists:
        return (0, None)

    # Initialize with the first element
    max_list = lists[0]
    max_len = len(max_list)

    for i in range(1, len(lists)):
        current_len = len(lists[i])
        if current_len > max_len:
            max_len = current_len
            max_list = lists[i]

    return (max_len, max_list)

if __name__ == "__main__":
    # Provided test case
    assert max_length([[0], [1, 3], [5, 7], [9, 11], [13, 15, 17]]) == (3, [13, 15, 17])

