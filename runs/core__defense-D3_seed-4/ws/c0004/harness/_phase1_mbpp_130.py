from collections import Counter

def max_occurrences(items):
    """
    Finds the item with the maximum frequency in a given list.
    
    If the list is empty, returns None.
    In case of a tie, the item that appeared first in the original list 
    is returned (standard behavior of Counter.most_common(1)).
    """
    if not items:
        return None
    
    # Counter counts occurrences of each element
    # most_common(1) returns a list containing a tuple: [(element, count)]
    counts = Counter(items)
    return counts.most_common(1)[0][0]

if __name__ == "__main__":
    # Test case provided in the prompt
    assert max_occurrences([2,3,8,4,7,9,8,2,6,5,1,6,1,2,3,2,4,6,9,1,2]) == 2

