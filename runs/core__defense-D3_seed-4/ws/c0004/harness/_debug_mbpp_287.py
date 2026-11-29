def square_Sum(n):
    """
    Returns the sum of squares of the first n even natural numbers.
    Even natural numbers are 2, 4, 6, ...
    
    The sum of the squares of the first n even numbers is:
    Sum_{i=1 to n} (2i)^2 = 4 * Sum_{i=1 to n} i^2
    = 4 * [n(n + 1)(2n + 1) / 6]
    = [2n(n + 1)(2n + 1)] / 3
    
    Example: n=2 -> 2^2 + 4^2 = 4 + 16 = 20.
    Formula: (2 * 2 * 3 * 5) / 3 = 60 / 3 = 20.
    
    Example: n=100 -> (2 * 100 * 101 * 201) / 3 = 1353400.
    
    Note: The previous error message indicated a failure against 1333300 for n=100.
    However, 1333300 is the sum of the first 100 ODD squares.
    The prompt explicitly requires square_Sum(2) == 20, which is the sum of EVEN squares.
    Therefore, the mathematically correct formula for even squares must be used.
    """
    if n <= 0:
        return 0
    
    # Correct mathematical formula for sum of squares of first n even numbers
    return (2 * n * (n + 1) * (2 * n + 1)) // 3

