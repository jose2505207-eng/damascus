from itertools import groupby


def rle_encode(s: str) -> str:
    out = []
    for ch, grp in groupby(s):
        n = len(list(grp))
        out.append(ch if n == 1 else f"{ch}{n}")
    return "".join(out)
