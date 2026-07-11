def median(nums: list[float]) -> float:
    if not nums:
        raise ValueError("median of empty sequence")
    s = sorted(nums)
    return s[len(s) // 2]
