def sum_column(path: str, column: str) -> float:
    with open(path, "r", encoding="utf-8", newline="") as fh:
        lines = [ln.strip("\r\n") for ln in fh]
    rows = [ln for ln in lines if ln.strip() != ""]
    if not rows:
        return 0.0
    header = rows[0].split(",")
    if column not in header:
        raise KeyError(column)
    idx = header.index(column)
    total = 0.0
    for row in rows[1:]:
        cells = row.split(",")
        cell = cells[idx].strip() if idx < len(cells) else ""
        if cell:
            total += float(cell)
    return total
