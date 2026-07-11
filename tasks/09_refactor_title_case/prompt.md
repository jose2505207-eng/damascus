# Fix the title-case function

`solution.py` contains an INCORRECT `title_case`:

```python
def title_case(s: str) -> str: ...
```

Fix it so that it returns `s` with each word capitalized: the first character
of each word uppercased and the remaining characters lowercased. Words are
separated by whitespace; collapse any run of whitespace to a single space and
strip leading/trailing whitespace. An apostrophe inside a word does **not**
start a new word (`"don't"` -> `"Don't"`, not `"Don'T"`).

- `title_case("hello   WORLD")` -> `"Hello World"`
- `title_case("")` -> `""`
