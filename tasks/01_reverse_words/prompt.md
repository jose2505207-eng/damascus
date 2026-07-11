# Reverse words

Implement in `solution.py`:

```python
def reverse_words(s: str) -> str: ...
```

Return the words of `s` in reverse order, joined by a single space.
A *word* is a maximal run of non-whitespace characters. Any run of
whitespace (spaces, tabs, newlines) separates words and must be collapsed.
Leading and trailing whitespace is ignored.

- `reverse_words("hello world")` -> `"world hello"`
- `reverse_words("  the   quick brown  ")` -> `"brown quick the"`
- An empty or all-whitespace string returns `""`.
