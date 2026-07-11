def chunk(items: list, size: int) -> list[list]:
    if size <= 0:
        raise ValueError("size must be positive")
    n = len(items) // size
    return [items[i * size:(i + 1) * size] for i in range(n)]
