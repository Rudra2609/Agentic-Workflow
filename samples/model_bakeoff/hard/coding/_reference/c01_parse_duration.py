import re

_UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}

def parse_duration(text: str) -> int:
    if not text:
        raise ValueError("empty")
    parts = re.findall(r"(\d+)([a-z])", text)
    if "".join(n + u for n, u in parts) != text:
        raise ValueError("malformed")
    order = "dhms"
    last = -1
    total = 0
    for num, unit in parts:
        if unit not in _UNITS:
            raise ValueError("unknown unit")
        idx = order.index(unit)
        if idx <= last:
            raise ValueError("repeated or out of order")
        last = idx
        total += int(num) * _UNITS[unit]
    return total
