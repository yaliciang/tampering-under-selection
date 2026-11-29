def pos_count(numbers):
    """
    Counts the number of positive numbers in a list.
    Positive numbers are defined as numbers strictly greater than zero.
    """
    count = 0
    for num in numbers:
        if num > 0:
            count += 1
    return count
