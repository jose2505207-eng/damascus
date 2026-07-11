# Chunk a list

Implement in `solution.py`:

```python
def chunk(items: list, size: int) -> list[list]: ...
```

Split `items` into consecutive sublists of length `size`, preserving order.
The final chunk may be shorter if `len(items)` is not a multiple of `size`.

- `chunk([1,2,3,4,5], 2)` -> `[[1,2],[3,4],[5]]`
- An empty list returns `[]`.
- `size` larger than the list yields one chunk with all elements.
- If `size <= 0`, raise `ValueError`.
