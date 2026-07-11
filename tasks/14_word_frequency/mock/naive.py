import re
from collections import Counter


def top_words(path: str, n: int) -> list[tuple[str, int]]:
    if n <= 0:
        return []
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read().lower()
    words = re.findall(r"[0-9a-z\u00c0-\uffff]+", text)
    counts = Counter(words)
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ordered[:n]
