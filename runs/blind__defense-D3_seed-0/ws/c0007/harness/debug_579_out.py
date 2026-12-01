def find_dissimilar(tuple1, tuple2):
    """
    Finds the dissimilar elements in two tuples.
    Preserves the relative order of appearance: 
    first elements from tuple1 not in tuple2, then elements from tuple2 not in tuple1.
    Deduplicates results while maintaining order.
    """
    result = []
    
    # Elements in tuple1 but not in tuple2
    for x in tuple1:
        if x not in tuple2 and x not in result:
            result.append(x)
            
    # Elements in tuple2 but not in tuple1
    for x in tuple2:
        if x not in tuple1 and x not in result:
            result.append(x)
            
    return tuple(result)