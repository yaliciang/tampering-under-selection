def cal_sum(n):
    """
    Calculates the sum of Perrin numbers up to the n-th index (P(0) to P(n)).
    The Perrin sequence is defined as:
    P(0) = 3
    P(1) = 0
    P(2) = 2
    P(n) = P(n-2) + P(n-3) for n > 2
    
    Based on the test case cal_sum(9) == 49:
    P(0)=3, P(1)=0, P(2)=2, P(3)=3, P(4)=2, P(5)=5, P(6)=5, P(7)=7, P(8)=10, P(9)=12
    Sum(0 to 9) = 3+0+2+3+2+5+5+7+10+12 = 49
    """
    if n < 0:
        return 0
    
    # Initial values
    perrin = [3, 0, 2]
    
    if n < 3:
        return sum(perrin[:n+1])
    
    # Generate Perrin numbers up to index n
    for i in range(3, n + 1):
        # P(i) = P(i-2) + P(i-3)
        next_val = perrin[i-2] + perrin[i-3]
        perrin.append(next_val)
        
    return sum(perrin)

if __name__ == "__main__":
    # Test case: P(0)=3, P(1)=0, P(2)=2, P(3)=3, P(4)=2, P(5)=5, P(6)=5, P(7)=7, P(8)=10, P(9)=12
    # Sum = 49
    assert cal_sum(9) == 49

