def square_Sum(n):
    """
    Returns the sum of squares of the first n even natural numbers.
    Even natural numbers are 2, 4, 6, ...
    
    Formula: Sum_{i=1 to n} (2i)^2 = 4 * Sum_{i=1 to n} i^2
    Sum of first n squares = (n * (n + 1) * (2n + 1)) / 6
    Total = 4 * [n(n + 1)(2n + 1) / 6] = [2n(n + 1)(2n + 1)] / 3
    """
    if n < 0:
        # Depending on interpretation, negative n usually implies 0 elements
        return 0
    if n == 0:
        return 0
    
    # Using the mathematical formula for O(1) complexity
    # 2 * n * (n + 1) * (2 * n + 1) // 3
    return (2 * n * (n + 1) * (2 * n + 1)) // 3

# Test case provided
if __name__ == "__main__":
    assert square_Sum(2) == 20  # 2^2 + 4^2 = 4 + 16 = 20

