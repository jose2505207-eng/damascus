# Sum a CSV column

Implement in `solution.py`:

```python
def sum_column(path: str, column: str) -> float: ...
```

Read the comma-separated file at `path`. The first line is a header row of
column names. Sum the numeric values in the column named `column` over all
data rows and return the total as a float.

Rules:
- The file may use LF or CRLF (`\r\n`) line endings; handle both.
- Ignore completely blank lines (including a trailing newline).
- An empty cell contributes 0.
- If `column` is not present in the header, raise `KeyError`.
- With no data rows the sum is `0.0`.
