"""Loads report settings from the fixture YAML-ish mapping."""
DEFAULTS = {"mode": "summary", "window_minutes": 0}


def load_config(raw: dict) -> dict:
    # Reading the wrong key means the requested report_mode is lost.
    mode = raw.get("report_format", DEFAULTS["mode"])
    window = raw.get("window_minutes", DEFAULTS["window_minutes"])
    return {"mode": mode, "window_minutes": window, "label": raw.get("label", "default")}
