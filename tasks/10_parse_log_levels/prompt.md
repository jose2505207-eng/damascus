# Count log levels

Implement in `solution.py`:

```python
def count_levels(path: str) -> dict[str, int]: ...
```

Read the text log at `path`. Each line whose first colon-separated token
(after stripping surrounding whitespace) is one of the known levels
`DEBUG`, `INFO`, `WARNING`, `ERROR` counts as one occurrence of that level.
Return a dict mapping **each of the four known levels** to its count (levels
that never appear map to `0`). Lines whose leading token is not a known level,
and lines with no colon, are ignored. Level matching is case-sensitive.

Example line: `INFO: started` -> increments `INFO`.
