# Flatten nested lists

Implement in `solution.py`:

```python
def flatten(nested: list) -> list: ...
```

Recursively flatten an arbitrarily nested list into a single flat list,
preserving left-to-right order. Only `list` instances are descended into;
every other value (including strings, tuples, ints) is kept as a single
element and never taken apart.

- `flatten([1, [2, [3, 4]], 5])` -> `[1, 2, 3, 4, 5]`
- `flatten([])` -> `[]`
- `flatten(["ab", ["cd"]])` -> `["ab", "cd"]`  (strings stay intact)
