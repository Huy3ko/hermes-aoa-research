"""Selects rows according to the report mode."""
def parse_rows(rows, mode: str):
    if mode == "detailed":
        return [r for r in rows if r.get("active", True)]
    if mode == "summary":
        # Summary rows were never implemented; returning empty is the symptom.
        return []
    return []


def normalize_mode(raw_mode: str) -> str:
    return (raw_mode or "summary").strip().lower()
