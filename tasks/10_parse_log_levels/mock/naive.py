def count_levels(path: str) -> dict[str, int]:
    counts = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0}
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if ":" not in line:
                continue
            token = line.split(":", 1)[0].strip()
            counts[token] = counts.get(token, 0) + 1
    return counts
