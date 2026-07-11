def title_case(s: str) -> str:
    return " ".join(w[0].upper() + w[1:].lower() for w in s.split())
