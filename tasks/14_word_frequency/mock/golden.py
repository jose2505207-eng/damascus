import re
from collections import Counter


def top_words(path: str, n: int) -> list[tuple[str, int]]:
    if n <= 0:
        return []
    with open(path, "r", encoding="utf-8") as fh:
        words = re.findall(r"[^\W_]+", fh.read().lower(), flags=re.UNICODE)
    counts = Counter(words)
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ordered[:n]
