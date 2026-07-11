# Levenshtein edit distance

Implement in `solution.py`:

```python
def edit_distance(a: str, b: str) -> int: ...
```

Return the Levenshtein distance between strings `a` and `b`: the minimum number
of single-character insertions, deletions, or substitutions (each cost 1)
needed to transform `a` into `b`.

- `edit_distance("kitten", "sitting")` -> `3`
- `edit_distance("", "abc")` -> `3`
- `edit_distance("abc", "abc")` -> `0`

Works over unicode code points.
