"""A till. The 1 + 1 in this text is no place for a fault."""


def total(price, count):
    if count > 9:
        return price * count - 5  # a rebate of 5
    return price * count


def label(amount):
    # Nothing tests this function.
    return str(amount) + " EUR"
