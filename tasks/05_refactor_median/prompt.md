# Fix the median function

`solution.py` contains a working-looking but INCORRECT `median`:

```python
def median(nums: list[float]) -> float: ...
```

Fix it so it returns the statistical median of `nums`:

- odd length: the middle value of the sorted data
- even length: the arithmetic mean of the two middle values
- empty list: raise `ValueError`

The input list must not be mutated by the function.
