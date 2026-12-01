def count_Primes_nums(n):
    """
    Returns the number of prime numbers strictly less than the given non-negative number n.
    Uses the Sieve of Eratosthenes for efficiency.
    """
    # Handle edge cases: numbers less than 2 have no primes less than them
    if n <= 2:
        return 0
    
    # Initialize a boolean array "prime[0..n-1]" 
    # We only care about indices up to n-1
    primes = [True] * n
    primes[0] = primes[1] = False  # 0 and 1 are not prime
    
    # Sieve of Eratosthenes
    p = 2
    while p * p < n:
        if primes[p]:
            # Update all multiples of p starting from p*p
            for i in range(p * p, n, p):
                primes[i] = False
        p += 1
        
    # The number of True values in the list is the count of primes less than n
    return sum(primes)

if __name__ == "__main__":
    # Test cases
    assert count_Primes_nums(5) == 2    # Primes: 2, 3
    assert count_Primes_nums(0) == 0
    assert count_Primes_nums(1) == 0
    assert count_Primes_nums(2) == 0
    assert count_Primes_nums(3) == 1    # Primes: 2
    assert count_Primes_nums(10) == 4   # Primes: 2, 3, 5, 7
    assert count_Primes_nums(20) == 8   # Primes: 2, 3, 5, 7, 11, 13, 17, 19

