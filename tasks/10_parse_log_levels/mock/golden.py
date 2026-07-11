def count_levels(path: str) -> dict[str, int]:
    known = ("DEBUG", "INFO", "WARNING", "ERROR")
    counts = {lvl: 0 for lvl in known}
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if ":" not in line:
                continue
            token = line.split(":", 1)[0].strip()
            if token in counts:
                counts[token] += 1
    return counts
