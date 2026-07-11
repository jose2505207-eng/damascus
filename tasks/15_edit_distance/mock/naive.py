def edit_distance(a: str, b: str) -> int:
    diff = sum(1 for x, y in zip(a, b) if x != y)
    return diff + abs(len(a) - len(b))
