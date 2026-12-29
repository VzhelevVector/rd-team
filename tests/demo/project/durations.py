"""Durations as people write them."""


def format_duration(seconds):
    """3700 -> "1h 1m 40s"; parts that are zero are left out."""
    parts = []
    for name, size in (("h", 3600), ("m", 60), ("s", 1)):
        count, seconds = divmod(seconds, size)
        if count:
            parts.append(f"{count}{name}")
    return " ".join(parts) or "0s"
