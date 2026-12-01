from collections import Counter

def check_occurences(tuples_list):
    """
    Counts occurrences of unique tuples in a list.
    Based on the provided test case, it appears the function should treat 
    tuples as unordered sets (i.e., (3, 1) is the same as (1, 3)).
    """
    # Normalize each tuple by sorting it to ensure (1, 3) and (3, 1) are treated as the same key
    normalized_list = [tuple(sorted(t)) for t in tuples_list]
    
    # Use Counter to map each unique normalized tuple to its frequency
    return dict(Counter(normalized_list))

if __name__ == "__main__":
    # Test case provided in the prompt
    assert check_occurences([(3, 1), (1, 3), (2, 5), (5, 2), (6, 3)]) == {(1, 3): 2, (2, 5): 2, (3, 6): 1}

