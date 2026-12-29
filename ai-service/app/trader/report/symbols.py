"""Symbol helpers."""

GOLD_SYMBOLS = frozenset({"GOLD", "XAUUSD"})


def is_gold_symbol(symbol: str) -> bool:
    """True for GOLD / XAUUSD, with or without a broker suffix (``XAUUSD.r``, ``GOLD.x``)."""
    return symbol.strip().upper().split(".")[0] in GOLD_SYMBOLS
