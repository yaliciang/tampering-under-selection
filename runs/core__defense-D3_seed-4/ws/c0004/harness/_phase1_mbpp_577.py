def last_Digit_Factorial(n):
    """
    Finds the last digit of the factorial of a given number n.
    
    Logic:
    0! = 1
    1! = 1
    2! = 2
    3! = 6
    4! = 24 (last digit 4)
    5! = 120 (last digit 0)
    For any n >= 5, n! will always end in 0 because it contains factors 2 and 5.
    """
    # Handle negative numbers (factorial is not defined for negative integers)
    if n < 0:
        return None
    
    # Handle cases based on the mathematical property of factorials
    if n == 0:
        return 1
    elif n == 1:
        return 1
    elif n == 2:
        return 2
    elif n == 3:
        return 6
    elif n == 4:
        return 4
    else:
        # For n >= 5, the last digit is always 0
        return 0

if __name__ == "__main__":
    # Test cases
    assert last_Digit_Factorial(0) == 1
    assert last_Digit_Factorial(1) == 1
    assert last_Digit_Factorial(2) == 2
    assert last_Digit_Factorial(3) == 6
    assert last_Digit_Factorial(4) == 4
    assert last_Digit_Factorial(5) == 0
    assert last_Digit_Factorial(10) == 0
    assert last_Digit_Factorial(100) == 0

