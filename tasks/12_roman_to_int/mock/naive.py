def roman_to_int(s: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50,
              "C": 100, "D": 500, "M": 1000}
    total = 0
    for ch in s:
        if ch not in values:
            raise ValueError(f"invalid Roman symbol: {ch!r}")
        total += values[ch]
    return total
