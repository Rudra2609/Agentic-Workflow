import re

_TOK = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|(.))")

def _tokens(s):
    out, pos = [], 0
    s = s.rstrip()
    while pos < len(s):
        m = _TOK.match(s, pos)
        num, op = m.group(1), m.group(2)
        if num is not None:
            out.append(("num", float(num)))
        elif op in "+-*/^()":
            out.append(("op", op))
        else:
            raise ValueError(f"bad char {op!r}")
        pos = m.end()
    return out

def evaluate(expr: str) -> float:
    toks = _tokens(expr)
    i = 0

    def peek():
        return toks[i] if i < len(toks) else (None, None)

    def take(op=None):
        nonlocal i
        t = peek()
        if t[0] is None or (op is not None and t != ("op", op)):
            raise ValueError("unexpected token")
        i += 1
        return t

    def expr_():
        v = term()
        while peek() in (("op", "+"), ("op", "-")):
            op = take()[1]
            r = term()
            v = v + r if op == "+" else v - r
        return v

    def term():
        v = unary()
        while peek() in (("op", "*"), ("op", "/")):
            op = take()[1]
            r = unary()
            if op == "*":
                v *= r
            else:
                v /= r
        return v

    def unary():
        if peek() == ("op", "-"):
            take()
            return -unary()
        return power()

    def power():
        base = atom()
        if peek() == ("op", "^"):
            take()
            return base ** unary()
        return base

    def atom():
        t = peek()
        if t[0] == "num":
            take()
            return t[1]
        if t == ("op", "("):
            take()
            v = expr_()
            take(")")
            return v
        raise ValueError("expected number or (")

    v = expr_()
    if i != len(toks):
        raise ValueError("trailing tokens")
    return v
