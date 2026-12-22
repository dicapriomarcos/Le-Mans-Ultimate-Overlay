from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class OverlaySnapshot:
    """Minimal, ultra-fast telemetry snapshot for LMU Overlays."""
    timestamp: float = 0.0
    connected: bool = False
    in_realtime: bool = True  # True only when actually in the car driving (False in menus/loading)

    # Car & Track identity (used as key for Personal Best storage)
    track_name: str = ""
    car_name: str = ""
    car_class: str = ""
    in_pits: bool = False
    speed_kph: float = 0.0
    brake_pedal: float = 0.0  # 0.0 - 1.0 (mUnfilteredBrake)

    # Lap & distance data for PB + Live Delta
    lap: int = 0
    lap_start_et: float = 0.0
    lap_dist_m: float = 0.0
    lap_length_m: float = 0.0
    current_lap_time: float = 0.0
    last_lap_time: float = 0.0
    best_lap_time: float = 0.0
    lap_valid: bool = True  # mCountLapFlag == 2

    # Yellow Flag ahead
    yellow_flag_sector: Optional[int] = None
    yellow_flag_dist_m: Optional[float] = None
    yellow_flag_eta_sec: Optional[float] = None
    yellow_flag_car_class: Optional[str] = None
    yellow_flag_car_pos: Optional[int] = None

    # Blue Flag / Fast Multiclass Traffic behind
    blue_flag: bool = False
    fast_traffic_dist_m: Optional[float] = None
    fast_traffic_eta_sec: Optional[float] = None
    fast_traffic_car_class: Optional[str] = None
    fast_traffic_car_pos: Optional[int] = None


def format_lap_time(seconds: Optional[float]) -> str:
    if seconds is None or seconds <= 0.0:
        return "--:--.---"
    mins = int(seconds // 60)
    rem = seconds - mins * 60
    return f"{mins}:{rem:06.3f}"
