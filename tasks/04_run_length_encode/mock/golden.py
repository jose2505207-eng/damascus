from itertools import groupby


def rle_encode(s: str) -> str:
    return "".join(f"{ch}{len(list(grp))}" for ch, grp in groupby(s))
