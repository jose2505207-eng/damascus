def parse_config(path: str) -> dict[str, str]:
    result: dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("=")
            if len(parts) < 2:
                raise ValueError("bad line")
            result[parts[0].strip()] = parts[1].strip()
    return result
