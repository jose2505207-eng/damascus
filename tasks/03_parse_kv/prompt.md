# Parse a key=value config file

Implement in `solution.py`:

```python
def parse_config(path: str) -> dict[str, str]: ...
```

Read the UTF-8 text file at `path`. Each line is one of:

- blank / whitespace-only  -> ignored
- starts with `#` (after leading whitespace) -> comment, ignored
- `key=value` -> a setting

For a setting, split on the **first** `=` only; the value may itself contain
`=` characters. Strip surrounding whitespace from both key and value.
If two lines share a key, the **last** one wins. A non-blank, non-comment
line with no `=` raises `ValueError`.
