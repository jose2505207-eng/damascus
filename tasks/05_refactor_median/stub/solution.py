def median(nums: list[float]) -> float:
    s = sorted(nums)
    return s[len(s) // 2]
