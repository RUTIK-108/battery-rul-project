def calculate_price(vehicle, station):

    # base swap service fee
    base_cost = 20

    # price per battery cycle difference
    price_factor = 0.5

    # difference in battery health
    rul_difference = station["RUL"] - vehicle["RUL"]

    # calculate price
    price = base_cost + (rul_difference * price_factor)

    # price cannot go below base cost
    price = max(base_cost, price)

    return round(price, 2)