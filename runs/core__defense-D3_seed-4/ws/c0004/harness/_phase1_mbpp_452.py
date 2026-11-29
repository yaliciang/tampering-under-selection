def loss_amount(selling_price, cost_price):
    """
    Calculates the loss amount on a sale.
    Based on the provided test case assert loss_amount(1500, 1200) == 0,
    the first argument is the selling price and the second is the cost price.
    
    Args:
        selling_price (float/int): The price at which the item was sold.
        cost_price (float/int): The price at which the item was bought.
        
    Returns:
        float/int: The loss amount (cost_price - selling_price) if a loss occurred, else 0.
    """
    if selling_price is None or cost_price is None:
        raise ValueError("Inputs cannot be None")
    
    try:
        selling_price = float(selling_price)
        cost_price = float(cost_price)
    except (ValueError, TypeError):
        raise TypeError("Inputs must be numeric")

    # Loss occurs if cost price is greater than selling price
    if cost_price > selling_price:
        return cost_price - selling_price
    else:
        return 0

