"""Report runtime combining loader, parser and renderer."""
from .config_loader import load_config
from .parser import normalize_mode, parse_rows


def build_report(raw_config: dict, rows: list) -> dict:
    cfg = load_config(raw_config)
    mode = normalize_mode(cfg["mode"])
    selected = parse_rows(rows, mode)
    return {"mode": mode, "count": len(selected), "window_minutes": cfg["window_minutes"],
            "label": cfg["label"], "rows": selected}


# Expected: config report_mode=detailed must yield the detailed row count, not 0.
