def comb_sort(arr):
    """
    Sorts a list of elements using the Comb Sort algorithm.
    Comb Sort improves on Bubble Sort by using a gap to eliminate 'turtles' 
    (small values near the end of the list).
    """
    # Handle empty or single-element lists
    if not arr:
        return []
    
    # Create a copy of the input to ensure the original list is not mutated 
    # unexpectedly, and to handle cases where the input might be a tuple.
    arr = list(arr)
    n = len(arr)
    gap = n
    shrink = 1.3
    sorted_flag = False

    while not sorted_flag:
        # Update the gap value for the next comb
        gap = int(gap / shrink)
        if gap <= 1:
            gap = 1
            # If gap is 1, we are essentially doing a bubble sort.
            # We assume it's sorted unless a swap occurs.
            sorted_flag = True
        else:
            # While gap > 1, we cannot guarantee the list is sorted yet
            sorted_flag = False

        # Perform a "comb" pass
        for i in range(0, n - gap):
            if arr[i] > arr[i + gap]:
                arr[i], arr[i + gap] = arr[i + gap], arr[i]
                # If a swap happened and gap is 1, the list was not sorted
                if gap == 1:
                    sorted_flag = False

    return arr
