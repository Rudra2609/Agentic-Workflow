Write a generator `merge_sorted(*iterables)` that merges any number of individually sorted iterables into one sorted stream.

- It must be **lazy**: it may only pull from an input when it needs that input's next value (tests pass infinite
  generators and only take the first few results).
- Equal values keep the order of the inputs they came from (values from an earlier argument come first).
- Empty inputs are allowed. Do not use `heapq.merge`.
