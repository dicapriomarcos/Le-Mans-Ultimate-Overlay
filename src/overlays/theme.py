"""Shared Le Mans Ultimate / FIA WEC visual theme & persistent window positions."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
POS_FILE = CONFIG_DIR / "overlay_pos.json"
PB_FILE = CONFIG_DIR / "personal_bests.json"
SETTINGS_FILE = CONFIG_DIR / "overlay_settings.json"

# Authentic FIA WEC / Le Mans Ultimate HUD Palette
FONT_MAIN = "Bahnschrift SemiBold"
FONT_BOLD = "Bahnschrift"
FONT_MONO = "Bahnschrift SemiBold"

BG_DARK = "#0C0F14"
BG_PANEL = "#141922"
BORDER_SUBTLE = "#263042"
WEC_RED = "#E10600"
TEXT_PRIMARY = "#F4F6FA"
TEXT_MUTED = "#8E99AD"

FLAG_YELLOW = "#F5C518"
FLAG_BLUE = "#007AFF"

DELTA_GREEN = "#00E676"
DELTA_RED = "#FF3B30"
PB_PURPLE = "#BF5AF2"


def class_badge_colors(car_class: str | None) -> Tuple[str, str]:
    """Return (bg, fg) matching official WEC / LMU class colors."""
    c = (car_class or "").lower()
    if any(k in c for k in ("hyper", "lmh", "lmdh")):
        return "#E10600", "#FFFFFF"   # Hypercar Red
    if "lmp2" in c:
        return "#0066CC", "#FFFFFF"   # LMP2 Blue
    if "lmp3" in c:
        return "#7B2CBF", "#FFFFFF"   # LMP3 Purple
    if any(k in c for k in ("gt3", "lmgt3", "gte", "gt")):
        return "#F58220", "#0C0F14"   # LMGT3 / GTE Orange
    return "#1C2330", "#F4F6FA"


def load_positions() -> Dict[str, Tuple[int, int]]:
    defaults = {
        "flag": (730, 70),
        "delta": (760, 195),
        "brake": (805, 345),
    }
    try:
        if POS_FILE.exists():
            raw = json.loads(POS_FILE.read_text(encoding="utf-8"))
            # Backward compatibility with old flat {"x": ..., "y": ...}
            if "x" in raw and "y" in raw:
                defaults["flag"] = (int(raw["x"]), int(raw["y"]))
            else:
                for key in ("flag", "delta", "brake"):
                    if key in raw and isinstance(raw[key], dict):
                        defaults[key] = (int(raw[key]["x"]), int(raw[key]["y"]))
    except Exception:
        pass
    return defaults


def save_position(widget_key: str, x: int, y: int) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data: Dict[str, Dict[str, int]] = {}
        if POS_FILE.exists():
            raw = json.loads(POS_FILE.read_text(encoding="utf-8"))
            if "x" in raw and "y" in raw:
                data["flag"] = {"x": int(raw["x"]), "y": int(raw["y"])}
            elif isinstance(raw, dict):
                data = raw
        data[widget_key] = {"x": int(x), "y": int(y)}
        POS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_widget_settings() -> Dict[str, bool]:
    defaults = {
        "flag": True,
        "delta": True,
        "brake": True,
    }
    try:
        if SETTINGS_FILE.exists():
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in defaults:
                    if k in raw:
                        defaults[k] = bool(raw[k])
    except Exception:
        pass
    return defaults


def save_widget_settings(settings: Dict[str, bool]) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except Exception:
        pass
