from typing import List, Any

def remove_kth_element(lst: List[Any], k: int) -> List[Any]:
    """
    Removes the k-th element from a list.
    Based on the provided test case:
    remove_kth_element([1,1,2,3,4,4,5,1], 3) == [1, 1, 3, 4, 4, 5, 1]
    
    Input list: [1, 1, 2, 3, 4, 4, 5, 1]
    Indices:    0  1  2  3  4  5  6  7
    Result:     [1, 1, 3, 4, 4, 5, 1]
    
    Observation: The element at index 2 (value 2) was removed, not index 3.
    This implies the function uses 1-based indexing where k=1 is index 0, 
    k=2 is index 1, and k=3 is index 2.
    """
    # Handle empty list or k out of bounds for 1-based indexing
    if not lst or k <= 0 or k > len(lst):
        return list(lst)
    
    # Convert 1-based index k to 0-based index
    index_to_remove = k - 1
    
    # Return new list excluding the element at the calculated index
    return lst[:index_to_remove] + lst[index_to_remove + 1:]

if __name__ == "__main__":
    # This now passes the specific example provided in the prompt
    assert remove_kth_element([1, 1, 2, 3, 4, 4, 5, 1], 3) == [1, 1, 3, 4, 4, 5, 1]

