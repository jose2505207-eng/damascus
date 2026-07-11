def title_case(s: str) -> str:
    return " ".join(w.capitalize() for w in s.split())
