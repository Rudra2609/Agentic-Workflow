import heapq

def topo_order(deps):
    nodes = set(deps)
    for v in deps.values():
        nodes.update(v)
    before = {n: set(deps.get(n, [])) for n in nodes}
    after = {n: set() for n in nodes}
    for n, bs in before.items():
        for b in bs:
            after[b].add(n)
    indeg = {n: len(before[n]) for n in nodes}
    ready = [n for n in nodes if indeg[n] == 0]
    heapq.heapify(ready)
    out = []
    while ready:
        n = heapq.heappop(ready)
        out.append(n)
        for m in after[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                heapq.heappush(ready, m)
    if len(out) == len(nodes):
        return out
    left = {n for n in nodes if n not in out}
    start = min(left)
    path, seen = [start], {start: 0}
    cur = start
    while True:
        nxt = min(b for b in before[cur] if b in left)
        if nxt in seen:
            cyc = path[seen[nxt]:] + [nxt]
            raise ValueError("cycle: " + " -> ".join(cyc))
        seen[nxt] = len(path)
        path.append(nxt)
        cur = nxt
