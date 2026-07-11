# Fix order-preserving dedupe

`solution.py` contains an INCORRECT `dedupe`:

```python
def dedupe(items: list) -> list: ...
```

Fix it to return a new list with duplicate values removed, keeping only the
**first** occurrence of each value and preserving the original order.
All input values are hashable.

- `dedupe([3, 1, 2, 1, 3])` -> `[3, 1, 2]`
- `dedupe([])` -> `[]`
