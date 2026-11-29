def search(nums):
    """
    Finds the element that appears only once in a sorted array where 
    all other elements appear twice.
    
    Since the array is sorted, we can use a binary search approach to 
    achieve O(log n) time complexity.
    """
    if not nums:
        return None
    
    low = 0
    high = len(nums) - 1
    
    # Handle single element case
    if high == 0:
        return nums[0]

    while low <= high:
        mid = (low + high) // 2
        
        # Check if mid is the unique element
        # Ensure we don't go out of bounds
        is_left_diff = (mid == 0 or nums[mid] != nums[mid - 1])
        is_right_diff = (mid == len(nums) - 1 or nums[mid] != nums[mid + 1])
        
        if is_left_diff and is_right_diff:
            return nums[mid]
        
        # Determine which side to search
        # In a paired sorted array, the first occurrence of a pair 
        # is at an even index and the second at an odd index.
        # If this pattern is maintained, the unique element is further right.
        if mid % 2 == 0:
            if mid + 1 < len(nums) and nums[mid] == nums[mid + 1]:
                low = mid + 1
            else:
                high = mid - 1
        else:
            if mid - 1 >= 0 and nums[mid] == nums[mid - 1]:
                low = mid + 1
            else:
                high = mid - 1
                
    return None
