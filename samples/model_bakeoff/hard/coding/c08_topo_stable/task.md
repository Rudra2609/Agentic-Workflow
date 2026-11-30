Write `topo_order(deps: dict[str, list[str]]) -> list[str]`.

- `deps[x]` lists the nodes that must come **before** `x`. Nodes that only appear inside lists are nodes too.
- Return an order where every node comes after all of its dependencies; among nodes that are ready at the same time,
  pick the alphabetically smallest first (so the result is unique).
- If there is a cycle, raise `ValueError` whose message contains the nodes of one cycle joined by `" -> "` and
  starting and ending with the same node, e.g. `"b -> c -> b"`.
