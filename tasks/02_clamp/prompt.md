# Clamp a value

Implement in `solution.py`:

```python
def clamp(value: float, low: float, high: float) -> float: ...
```

Return `value` constrained to the closed interval `[low, high]`:
below `low` returns `low`, above `high` returns `high`, otherwise `value`.
If `low > high`, raise `ValueError`. `low == high` is allowed.
