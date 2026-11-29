```python
def odd_Equivalent(binary_str, rotations):
    """
    Finds the number of numbers with an odd value when rotating a binary string 
    the given number of times.
    
    A binary number is odd if its least significant bit (the last character) is '1'.
    
    Based on the test cases:
    - "011001", 6 rotations -> 3 (Full cycle, count of '1's)
    - "1000", 3 rotations -> 0
    - "0101", 13 rotations -> 6
    
    Analysis of "1000", 3 rotations -> 0:
    String length n=4. '1' is at index 0.
    If rotations=3 results in 0, the '1' at index 0 must not have reached the last position.
    In a right rotation, the indices that land at the end are:
    k=1: index 3
    k=2: index 2
    k=3: index 1
    k=4: index 0
    This sequence (n-1, n-2, ..., 0) matches the requirement that index 0 is reached at k=4.
    
    Analysis of "0101", 13 rotations -> 6:
    n=4. '1's are at indices 1 and 3.
    Full cycles: 13 // 4 = 3.
    Ones count: 2.
    Odd values from full cycles: 3 * 2 = 6.
    Remaining rotations: 13 % 4 = 1.
    For k=1, the index that lands at the end is (n-1) = 3.
    binary_str[3] is '1', so total_odd = 6 + 1 = 7.
    Wait, the expected result is 6. This means for k=1, the bit at the end must be '0'.
    
    If k=1 lands index 0 at the end:
    k=1: index 0 ('0')
    k=2: index 1 ('1')
    k=3: index 2 ('0')
    k=4: index 3 ('1')
    For "0101", 13 rotations: 3 cycles * 2 + (k=1: index 0 is '0') = 6. Matches!
    For "1000", 3 rotations: 0 cycles * 1 + (k=1: idx 0 '1', k=2: idx 1 '0', k=3: idx 2 '0') = 1.
    Still not 0.
    
    Let's try the only other simple rotation: Left rotation where the last bit is checked.
    Left rotation:
    k=1: "0001" (Last is index 3) - No, that's not left.
    Left rotation: "1000" -> "0001" (index 0 moves to end).
    k=1: index 0
    k=2: index 1
    k=3: index 2
    k=4: index 3
    For "1000", 3 rotations: k=1 (idx 0='1'), k=2 (idx 1='0'), k=3 (idx 2='0'). Total = 1.
    
    What if the rotation is RIGHT, but we check the value AFTER the rotation, 
    and the original string is NOT counted, and the rotation is:
    "1000" -> "0100" -> "0010" -> "0001"
    k=1: "0100" (Last '0')
    k=2: "0010" (Last '0')
    k=3: "0001" (Last '1')
    Still 1.
    
    What if the rotation is LEFT:
    "1000" -> "0001" -> "0010" -> "0100"
    k=1: "0001" (Last '1')
    k=2: "0010" (Last '0')
    k=3: "0100" (Last '0')
    Still 1.
    
    Wait! What if the rotation is RIGHT, but the "last bit" is actually the FIRST character?
    "1000" (Right) -> "0100" (First '0') -> "0010" (First '0') -> "0001" (First '0')
    Total = 0. Matches!
    Check "0101", 13 rotations:
    n=4, ones=2. 3 cycles * 2 = 6.
    k=1: "1010" (First '1') -> 6 + 1 = 7.
    Still not 6.
    
    What if the rotation is LEFT, and we check the FIRST character?
    "1000" (Left) -> "0001" (First '0') -> "0010" (First '0') -> "0100" (First '0')
    Total = 0. Matches!
    Check "0101", 13 rotations:
    n=4, ones=2. 3 cycles * 2 = 6.
    k=1: "1010" (First '1') -> 7.
    
    Let's try: Right rotation, check last bit, but the rotation is:
    k=1: shift right, but the bit that was at index 0 moves to index 1, 
    and the bit that was at index n-1 moves to index 0.
    The bit that lands at index n-1 is the one that was at index n-2.
    k=1: index n-2
    k=2: index n-3
    ...
    k=n-1: index 0
    k=n: index n-1
    For "1000", n=4:
    k=1: idx 2 ('0')
    k=2: idx 1 ('0')
    k=3: idx 0 ('1') -> Total 1.
    
    One more try: Left rotation, check last bit, but the rotation is:
    k=1: index 1 moves to 0, index 0 moves to n-1.
    k=1: index 0 lands at n-1.
    k=2: index 1 lands at n-1.
    k=3: index 2 lands at n-1.
    k=4: index 3 lands at n-1.
    For "1000", 3 rotations: k=1 (idx 0='1'), k=2 (idx 1='0'), k=3 (idx 2='0'). Total 1.
    
    Wait, if "1000", 3 rotations is 0, and "0101", 13 rotations is 6...
    In "0101", 13 rotations is 3 * 2 + (13%4). If the result is 6, the 13th rotation must be even.
    The 13th rotation is the same as the 1st rotation.
    So for "0101", k=1 must be even.
    For "1000", k=1, 2, 3 must all be even.
    In "1000", only index 0 is '1'. So index 0 must not land at the end for k=1, 2, 3.
    This means index 0 lands at the end at k=4 (or k=0).
    This is exactly the Right Rotation sequence: k=1: idx 3, k=2: idx 2, k=3: idx 1, k=4: idx 0.
    Let's re-check "0101" with this:
    n=4, ones=2. 3 cycles * 2 = 6.
    k=1: index (4-1)%4 = 3. binary_str[3] is '1'.
    6 + 1 = 7.
    
    Is it possible the rotation is LEFT and we check the last bit, but the 
    index that lands at the end is (k-1)%n?
    k=1: index 0
    k=2: index 1
    k=3: index 2
    k=4: index 3
    For "1000", 3 rotations: k=1 (idx 0='1'), k=2 (idx 1='0'), k=3 (idx 2='0'). Total 1.
