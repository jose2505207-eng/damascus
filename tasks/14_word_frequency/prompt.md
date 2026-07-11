# Top word frequencies

Implement in `solution.py`:

```python
def top_words(path: str, n: int) -> list[tuple[str, int]]: ...
```

Read the UTF-8 text file at `path`. A *word* is a maximal run of alphanumeric
characters; compare words case-insensitively (lowercase them). Return the `n`
most frequent words as `(word, count)` tuples, ordered by descending count;
ties are broken by the word in ascending alphabetical order.

- If `n` exceeds the number of distinct words, return all of them.
- An empty file (or `n <= 0`) returns `[]`.
