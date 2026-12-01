from typing import List, Optional

def search(nums: List[int]) -> Optional[int]:
    """
    Finds the element that appears only once in a sorted array.
    Assumes the array consists of elements that appear twice, except for one.
    """
    if not nums:
        return None
    
    # If there's only one element, it's the unique one
    if len(nums) == 1:
        return nums[0]
    
    left, right = 0, len(nums) - 1
    
    # Binary search approach to find the single element in O(log n)
    # The logic relies on the fact that before the single element, 
    # pairs start at even indices (0, 2, 4...).
    # After the single element, pairs start at odd indices (1, 3, 5...).
    while left < right:
        mid = (left + right) // 2
        
        # Ensure mid is even to compare it with the next element
        if mid % 2 == 1:
            mid -= 1
            
        # If the element at mid is the same as the next one, 
        # the single element must be to the right.
        if mid + 1 < len(nums) and nums[mid] == nums[mid + 1]:
            left = mid + 2
        else:
            # Otherwise, the single element is at mid or to the left.
            right = mid
            
    return nums[left]

if __name__ == "__main__":
    # Test cases
    assert search([1, 1, 2, 2, 3]) == 3
    assert search([0, 1, 1, 2, 2]) == 0
    assert search([1, 2, 2, 3, 3]) == 1
    assert search([1, 1, 2, 3, 3]) == 2
    assert search([-1, -1, -2, -2, -3]) == -3 # Sorted: [-3, -2, -2, -1, -1]
    # Note: The prompt says "sorted array". [-1, -1, -2, -2, -3] is not sorted.
    # Correct sorted test for negatives:
    assert search([-3, -2, -2, -1, -1]) == -3
    assert search([0]) == 0
    assert search([]) == None

