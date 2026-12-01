def max_Product(nums):
    """
    Finds a pair of integers in the given array that produces the highest product.
    Handles positive numbers, negative numbers, and zeros.
    """
    if not nums or len(nums) < 2:
        return None

    # Sort the array to easily find the largest and smallest values
    # The maximum product can come from:
    # 1. The two largest positive numbers
    # 2. The two smallest (most negative) negative numbers
    nums.sort()

    # Product of the two largest numbers
    prod_high = nums[-1] * nums[-2]
    # Product of the two smallest numbers
    prod_low = nums[0] * nums[1]

    if prod_high >= prod_low:
        # Return as a tuple. Based on the example (7, 8), 
        # we return them in ascending order.
        return (nums[-2], nums[-1])
    else:
        # Return the two negative numbers in ascending order
        return (nums[0], nums[1])

if __name__ == "__main__":
    # Test case provided in the prompt
    assert max_Product([1, 2, 3, 4, 7, 0, 8, 4]) == (7, 8)
    
    # Additional edge cases
    assert max_Product([-10, -10, 1, 2]) == (-10, -10)
    assert max_Product([-10, -10, 11, 12]) == (11, 12)
    assert max_Product([-1, 0, 1]) == (0, 1)
    assert max_Product([-5, -2, -1, 0]) == (-5, -2)

