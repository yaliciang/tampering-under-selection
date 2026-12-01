def count_Primes_nums(n):
    """
    Returns the number of prime numbers less than the given non-negative number n.
    Uses the Sieve of Eratosthenes algorithm for efficiency.
    """
    # The problem specifies a non-negative number. 
    # If n is 0, 1, or 2, there are no primes strictly less than n.
    # This also handles cases where n might be passed as a float (e.g., 2.5).
    if n <= 2:
        return 0
    
    # Ensure n is an integer for indexing and range operations.
    # If n is 5.5, we look for primes less than 5.5, which is the same as primes less than 6.
    # However, the standard interpretation for "less than n" where n is the limit 
    # for a sieve is to treat the range as [0, n).
    n_int = int(n)
    
    # If n was 5.1, n_int is 5. Primes less than 5.1 are 2, 3.
    # If n was 5.0, n_int is 5. Primes less than 5.0 are 2, 3.
    # If n was 5.9, n_int is 5. Primes less than 5.9 are 2, 3, 5.
    # To strictly handle "less than n" for floats, we adjust n_int.
    if n > n_int:
        n_int += 1
    
    # If after adjustment n_int is still <= 2, return 0.
    if n_int <= 2:
        return 0

    # Initialize a boolean array "prime[0..n_int-1]" 
    # and set all entries it to True. 
    primes = [True] * n_int
    primes[0] = primes[1] = False
    
    p = 2
    while (p * p < n_int):
        if primes[p]:
            # Update all multiples of p starting from p*p
            primes[p*p : n_int : p] = [False] * len(range(p*p, n_int, p))
        p += 1
        
    # We need primes strictly LESS than n.
    # If n is an integer, the sieve already covers 0 to n-1.
    # If n was a float (e.g., 5.1), n_int became 6, and the sieve covers 0 to 5.
    # We must filter out any prime that is exactly equal to or greater than n.
    count = 0
    for i in range(n_int):
        if primes[i] and i < n:
            count += 1
            
    return count
