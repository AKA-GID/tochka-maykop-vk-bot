import re


def positive(value):
    return value if type(value) is int and 0 < value < 2**63 else None


def valid_ts(value):
    return type(value) in (str, int) and re.fullmatch(r"[0-9]{1,24}", str(value)) is not None
