# Roman numeral to integer

Implement in `solution.py`:

```python
def roman_to_int(s: str) -> int: ...
```

Convert an uppercase Roman numeral string to its integer value, honoring
subtractive notation (`IV`=4, `IX`=9, `XL`=40, `XC`=90, `CD`=400, `CM`=900).
Symbols: `I`=1, `V`=5, `X`=10, `L`=50, `C`=100, `D`=500, `M`=1000.

- The empty string returns `0`.
- Any character outside the seven symbols raises `ValueError`.
