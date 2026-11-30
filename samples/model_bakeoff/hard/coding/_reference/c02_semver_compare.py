import re

_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
                 r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
                 r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$")

def _parse(v):
    m = _RE.match(v)
    if not m:
        raise ValueError(f"invalid version {v!r}")
    pre = m.group(4).split(".") if m.group(4) else []
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))), pre

def _cmp(x, y):
    return (x > y) - (x < y)

def compare(a: str, b: str) -> int:
    (na, pa), (nb, pb) = _parse(a), _parse(b)
    if na != nb:
        return _cmp(na, nb)
    if not pa or not pb:
        return _cmp(not pa, not pb)
    for x, y in zip(pa, pb):
        if x == y:
            continue
        xd, yd = x.isdigit(), y.isdigit()
        if xd and yd:
            return _cmp(int(x), int(y))
        if xd != yd:
            return -1 if xd else 1
        return _cmp(x, y)
    return _cmp(len(pa), len(pb))
