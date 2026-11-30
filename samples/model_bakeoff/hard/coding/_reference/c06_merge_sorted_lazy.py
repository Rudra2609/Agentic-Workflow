def merge_sorted(*iterables):
    its = [iter(x) for x in iterables]
    heads = {}
    for idx, it in enumerate(its):
        for v in it:
            heads[idx] = v
            break
    while heads:
        best = None
        for idx in sorted(heads):
            if best is None or heads[idx] < heads[best]:
                best = idx
        yield heads[best]
        nxt = next(its[best], _SENTINEL)
        if nxt is _SENTINEL:
            del heads[best]
        else:
            heads[best] = nxt

_SENTINEL = object()
