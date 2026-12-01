def loss_amount(selling_price, cost_price):
    """
    Calculates the loss amount on a sale.
    Based on the provided test case loss_amount(1500, 1200) == 0,
    the first argument is the selling price and the second is the cost price.
    Loss occurs if cost_price > selling_price.
    """
    if cost_price > selling_price:
        return cost_price - selling_price
    return 0
