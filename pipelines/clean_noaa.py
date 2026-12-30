from decimal import Decimal, InvalidOperation


def parse_damage(value: str | None) -> Decimal | None:
    """Convert NOAA damage values such as '2.00K' to dollars."""
    if value is None:
        return None

    text = value.strip().upper()
    if not text:
        return None

    multipliers = {
        "K": Decimal("1000"),
        "M": Decimal("1000000"),
        "B": Decimal("1000000000"),
    }

    multiplier = Decimal("1")
    if text[-1] in multipliers:
        multiplier = multipliers[text[-1]]
        text = text[:-1]

    try:
        amount = Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"Invalid damage value: {value!r}") from error

    if amount < 0:
        raise ValueError(f"Damage cannot be negative: {value!r}")

    return amount * multiplier