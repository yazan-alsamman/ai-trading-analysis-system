"""The one exception the parser raises. Messages never carry text taken from the report."""


class ReportParseError(ValueError):
    """The bytes are not a readable English MT5 Trade History Report."""
