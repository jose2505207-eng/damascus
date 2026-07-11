def sum_column(path: str, column: str) -> float:
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    header = lines[0].split(",")
    if column not in header:
        raise KeyError(column)
    idx = header.index(column)
    total = 0.0
    for row in lines[1:]:
        if row == "":
            continue
        total += float(row.split(",")[idx])
    return total
