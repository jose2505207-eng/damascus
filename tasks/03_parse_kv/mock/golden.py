def parse_config(path: str) -> dict[str, str]:
    result: dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError(f"no '=' in line: {raw!r}")
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result
