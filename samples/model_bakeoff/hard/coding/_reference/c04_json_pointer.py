import re

def resolve(doc, pointer: str):
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        raise ValueError("pointer must start with /")
    cur = doc
    for raw in pointer[1:].split("/"):
        tok = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict):
            if tok not in cur:
                raise KeyError(tok)
            cur = cur[tok]
        elif isinstance(cur, list):
            if not re.fullmatch(r"0|[1-9]\d*", tok):
                raise KeyError(tok)
            idx = int(tok)
            if idx >= len(cur):
                raise KeyError(tok)
            cur = cur[idx]
        else:
            raise KeyError(tok)
    return cur
