def flatten(nested: list) -> list:
    result: list = []
    for item in nested:
        if isinstance(item, list):
            result += flatten(item)
        else:
            result.append(item)
    return result
