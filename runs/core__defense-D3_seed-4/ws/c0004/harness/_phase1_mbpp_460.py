from typing import List, Any

def Extract(lists: List[List[Any]]) -> List[Any]:
    """
    Extracts the first element of each sublist from a list of lists.
    
    Args:
        lists: A list containing sublists.
        
    Returns:
        A list containing the first element of each non-empty sublist.
        If a sublist is empty, it is skipped to avoid IndexError.
    """
    # Using a list comprehension to extract the first element [0] of each sublist.
    # The 'if sub' condition ensures we only attempt to access index 0 
    # if the sublist is not empty, preventing crashes on empty sublists.
    return [sub[0] for sub in lists if sub]

if __name__ == "__main__":
    # Provided test case
    assert Extract([[1, 2], [3, 4, 5], [6, 7, 8, 9]]) == [1, 3, 6]
    
    # Edge case: Empty input list
    assert Extract([]) == []
    
    # Edge case: List containing empty sublists
    assert Extract([[1], [], [2], []]) == [1, 2]
    
    # Edge case: Mixed types and negative numbers
    assert Extract([[-1, 0], [0, 1], ["a", "b"]]) == [-1, 0, "a"]

