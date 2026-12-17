"""Phase 9 Nanolize toggle helpers (lab-only)."""

from __future__ import annotations

NANO_ENV = {"LAB_NANOLIZE": "1", "LAB_NANOLIZE_REV": "p9-1"}


def env_for(variant: str) -> dict:
    """Environment passed by scripts/run_phase9.py only for nano arms (B, D)."""
    return dict(NANO_ENV)
