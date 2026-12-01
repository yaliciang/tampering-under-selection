def loss_amount(selling_price, cost_price):
    """
    Calculates the loss amount on a sale.
    
    Based on the test case assert loss_amount(1500, 1200) == 0,
    the first argument is the selling price and the second is the cost price.
    
    A loss occurs if the cost price is greater than the selling price.
    The loss amount is calculated as (cost_price - selling_price).
    
    Args:
        selling_price (float/int): The price at which the item was sold.
        cost_price (float/int): The price at which the item was bought.
        
    Returns:
        float/int: The loss amount if cost_price > selling_price, else 0.
    """
    if selling_price is None or cost_price is None:
        raise TypeError("Inputs must be numeric values.")

    # A loss occurs if the cost price is strictly greater than the selling price.
    # This logic holds for positive numbers, zeros, and negative numbers.
    # Example: cost_price = -100, selling_price = -200 -> -100 > -200 is True.
    # Loss = -100 - (-200) = 100.
    if cost_price > selling_price:
        return cost_price - selling_price
    
    return 0

