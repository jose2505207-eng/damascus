# Run-length encoding

Implement in `solution.py`:

```python
def rle_encode(s: str) -> str: ...
```

Encode `s` by replacing each maximal run of one repeated character with that
character followed by the run length as a decimal integer — **always**
including the count, even when the run length is 1.

- `rle_encode("aaabbc")` -> `"a3b2c1"`
- `rle_encode("abc")` -> `"a1b1c1"`
- `rle_encode("")` -> `""`

Works for any characters, including unicode.
