def comb_sort(arr):
    """
    Sorts a list of elements using the Comb Sort algorithm.
    Comb Sort improves on Bubble Sort by using a gap to eliminate 'turtles' 
    (small values near the end of the list).
    """
    # Handle empty or single-element lists
    if not arr:
        return []
    
    # Create a copy to avoid mutating the original list if desired, 
    # though standard sort functions often mutate. To match the assert 
    # return value, we work on a copy or return the mutated list.
    data = list(arr)
    n = len(data)
    gap = n
    shrink = 1.3
    sorted_flag = False

    while not sorted_flag:
        # Update the gap value for the next comb
        gap = int(gap / shrink)
        if gap <= 1:
            gap = 1
            # If gap is 1, we are essentially doing a bubble sort.
            # If no swaps occur during a full pass with gap=1, the list is sorted.
            sorted_flag = True
        else:
            # While gap > 1, we cannot guarantee the list is sorted yet.
            sorted_flag = False

        # Perform a "comb" pass
        for i in range(0, n - gap):
            if data[i] > data[i + gap]:
                data[i], data[i + gap] = data[i + gap], data[i]
                # If a swap happened and gap is 1, we aren't finished yet.
                if gap == 1:
                    sorted_flag = False

    return data

if __name__ == "__main__":
    # Test case provided in the prompt
    assert comb_sort([5, 15, 37, 25, 79]) == [5, 15, 25, 37, 79]
    # Additional edge cases
    assert comb_sort([]) == []
    assert comb_sort([1]) == [1]
    assert comb_sort([-5, -1, -10, 0, 5]) == [-10, -5, -1, 0, 5]
    assert comb_sort([2, 2, 1, 1]) == [1, 1, 2, 2]

