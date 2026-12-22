"""Personal Best (PB) lap & distance-time trace storage per (track, car).

Records a 20m-resolution distance -> lap_time trace during every valid lap.
When a new Personal Best is completed for the current (track, car), saves both
the PB lap time and its full trace to `config/personal_bests.json` so you get
accurate real-time Delta comparison every time you drive that combo again.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.telemetry.models import OverlaySnapshot

SAMPLE_STEP_M = 20  # 20-meter buckets along the lap


@dataclass
class BrakePoint:
    dist_m: float
    max_brake: float   # 0.0 - 1.0 peak brake pressure in PB
    entry_kph: float = 0.0


@dataclass
class BrakeCue:
    """Real-time braking assistant cue relative to PB brake points."""
    stage: str = "idle"          # "idle", "prepare", "brake"
    dist_m: Optional[float] = None
    eta_sec: Optional[float] = None
    target_brake_pct: int = 0
    progress: float = 0.0        # 0.0 -> 1.0 countdown fill


@dataclass
class PersonalBestRecord:
    track_name: str
    car_name: str
    best_lap_sec: float
    lap_length_m: float
    updated_at: float
    # Sorted list of [dist_m, elapsed_lap_time_sec]
    trace: List[List[float]] = field(default_factory=list)
    # Recorded braking zones from PB lap: [{"dist_m": ..., "max_brake": ..., "entry_kph": ...}]
    brake_points: List[dict] = field(default_factory=list)

    def has_full_trace(self) -> bool:
        """True only if trace covers at least 85% of the track (rejects partial/aborted laps)."""
        if len(self.trace) < 30 or self.lap_length_m < 100.0:
            return False
        first_d = self.trace[0][0]
        last_d = self.trace[-1][0]
        return first_d <= 200.0 and last_d >= self.lap_length_m * 0.85

    def lookup_time_at_dist(self, dist_m: float) -> Optional[float]:
        """Linearly interpolate the PB elapsed time at exact `dist_m`.
        Returns None if no full-lap distance-time trace has been recorded yet.
        """
        if not self.has_full_trace():
            return None

        # Binary search in sorted trace
        lo, hi = 0, len(self.trace) - 1
        if dist_m <= self.trace[0][0]:
            return self.trace[0][1]
        if dist_m >= self.trace[hi][0]:
            return self.trace[hi][1]

        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if self.trace[mid][0] <= dist_m:
                lo = mid
            else:
                hi = mid

        d0, t0 = self.trace[lo]
        d1, t1 = self.trace[hi]
        if d1 <= d0:
            return t0
        frac = (dist_m - d0) / (d1 - d0)
        return t0 + frac * (t1 - t0)


@dataclass
class DeltaState:
    pb_sec: Optional[float] = None
    live_delta_sec: Optional[float] = None     # Negative = FASTER than PB (green), Positive = SLOWER (red)
    estimated_lap_sec: Optional[float] = None
    just_set_new_pb: bool = False
    brake_cue: BrakeCue = field(default_factory=BrakeCue)


class PersonalBestTracker:
    """Tracks live laps, persists PBs per (track, car), and computes live Delta."""

    def __init__(self, store_path: Path) -> None:
        self.store_path = store_path
        self._records: Dict[str, PersonalBestRecord] = {}
        self._load()

        # Active lap recording state
        self._active_key: Optional[str] = None
        self._active_lap: Optional[int] = None
        self._active_lap_start_et: float = -1.0
        self._entered_pits_this_lap: bool = False
        self._active_trace: Dict[int, float] = {}  # bucket_m -> elapsed_sec
        self._last_completed_trace: List[List[float]] = []
        self._active_brake_points: List[dict] = []
        self._last_completed_brake_points: List[dict] = []
        self._in_brake_zone: bool = False
        self._current_bp: Optional[dict] = None
        self._ema_delta: Optional[float] = None
        self._new_pb_banner_until: float = 0.0

    @staticmethod
    def make_key(track_name: str, car_name: str) -> str:
        return f"{track_name.strip()} || {car_name.strip()}"

    def _load(self) -> None:
        if not self.store_path.exists():
            return
        try:
            raw = json.loads(self.store_path.read_text(encoding="utf-8"))
            for key, item in raw.items():
                self._records[key] = PersonalBestRecord(
                    track_name=item["track_name"],
                    car_name=item["car_name"],
                    best_lap_sec=float(item["best_lap_sec"]),
                    lap_length_m=float(item.get("lap_length_m", 0.0)),
                    updated_at=float(item.get("updated_at", 0.0)),
                    trace=item.get("trace", []),
                    brake_points=item.get("brake_points", []),
                )
        except Exception:
            self._records = {}

    def _save(self) -> None:
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                k: {
                    "track_name": rec.track_name,
                    "car_name": rec.car_name,
                    "best_lap_sec": round(rec.best_lap_sec, 4),
                    "lap_length_m": round(rec.lap_length_m, 1),
                    "updated_at": rec.updated_at,
                    "trace": rec.trace,
                    "brake_points": rec.brake_points,
                }
                for k, rec in self._records.items()
            }
            self.store_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def get_pb(self, track_name: str, car_name: str) -> Optional[PersonalBestRecord]:
        if not track_name or not car_name:
            return None
        return self._records.get(self.make_key(track_name, car_name))

    def reset_pb(self, track_name: str, car_name: str) -> bool:
        key = self.make_key(track_name, car_name)
        if key in self._records:
            del self._records[key]
            self._save()
            return True
        return False

    def update(self, snap: OverlaySnapshot) -> DeltaState:
        if not snap.connected or not snap.track_name or not snap.car_name:
            return DeltaState()

        key = self.make_key(snap.track_name, snap.car_name)

        # Reset active lap buffer if track/car changed
        if key != self._active_key:
            self._active_key = key
            self._active_lap = snap.lap
            self._active_lap_start_et = snap.lap_start_et
            self._entered_pits_this_lap = snap.in_pits
            self._active_trace = {}
            self._last_completed_trace = []
            self._active_brake_points = []
            self._last_completed_brake_points = []
            self._in_brake_zone = False
            self._current_bp = None
            self._ema_delta = None

        rec = self._records.get(key)

        # 1. Detect lap completion (either mTotalLaps incremented OR mLapStartET advanced cleanly)
        lap_incremented = (self._active_lap is not None and snap.lap > self._active_lap)
        lap_et_advanced = (
            self._active_lap_start_et > 0.0
            and snap.lap_start_et > 0.0
            and (snap.lap_start_et - self._active_lap_start_et) > 10.0
        )
        if lap_incremented or lap_et_advanced:
            # Finalize any open brake zone at line crossing
            self._close_current_brake_zone()
            sorted_trace = [[float(d), round(t, 4)] for d, t in sorted(self._active_trace.items())]
            trace_is_complete = (
                len(sorted_trace) >= 30
                and snap.lap_length_m >= 100.0
                and sorted_trace[0][0] <= 200.0
                and sorted_trace[-1][0] >= snap.lap_length_m * 0.85
            )
            if trace_is_complete and not self._entered_pits_this_lap:
                self._last_completed_trace = sorted_trace
                self._last_completed_brake_points = list(self._active_brake_points)
            else:
                self._last_completed_trace = []
                self._last_completed_brake_points = []

            completed_time = snap.last_lap_time
            if completed_time > 10.0 and not self._entered_pits_this_lap:
                is_faster = (rec is None) or (completed_time < rec.best_lap_sec - 0.001)
                needs_backfill = (
                    (rec is not None)
                    and ((not rec.has_full_trace()) or (len(rec.brake_points) == 0 and len(self._last_completed_brake_points) > 0))
                    and trace_is_complete
                    and (completed_time <= rec.best_lap_sec + 5.0)
                )
                if is_faster:
                    rec = PersonalBestRecord(
                        track_name=snap.track_name,
                        car_name=snap.car_name,
                        best_lap_sec=completed_time,
                        lap_length_m=snap.lap_length_m,
                        updated_at=time.time(),
                        trace=self._last_completed_trace if trace_is_complete else (rec.trace if (rec and rec.has_full_trace()) else []),
                        brake_points=self._last_completed_brake_points if trace_is_complete else (rec.brake_points if rec else []),
                    )
                    self._records[key] = rec
                    self._save()
                    self._new_pb_banner_until = snap.timestamp + 6.0
                elif needs_backfill and rec is not None:
                    if not rec.has_full_trace():
                        rec.trace = self._last_completed_trace
                    if len(rec.brake_points) == 0 and self._last_completed_brake_points:
                        rec.brake_points = self._last_completed_brake_points
                    rec.lap_length_m = snap.lap_length_m
                    rec.updated_at = time.time()
                    self._save()

            # Start fresh trace & brake zones for new lap
            self._active_lap = snap.lap
            self._active_lap_start_et = snap.lap_start_et
            self._entered_pits_this_lap = snap.in_pits
            self._active_trace = {}
            self._active_brake_points = []
            self._in_brake_zone = False
            self._current_bp = None
            self._ema_delta = None
        elif snap.lap_start_et > 0.0 and self._active_lap_start_et <= 0.0:
            self._active_lap_start_et = snap.lap_start_et

        # Reset active lap if driver escaped to garage / restarted session (lap_start_et went backwards or lap dropped)
        if self._active_lap is not None and snap.lap < self._active_lap:
            self._active_lap = snap.lap
            self._active_lap_start_et = snap.lap_start_et
            self._entered_pits_this_lap = True
            self._active_trace = {}
            self._active_brake_points = []
            self._in_brake_zone = False
            self._current_bp = None
            self._ema_delta = None

        # 2. Safety net: if LMU's official session best_lap_time is faster than our stored PB
        if snap.best_lap_time > 10.0 and (rec is None or snap.best_lap_time < rec.best_lap_sec - 0.001):
            has_valid_last = (
                len(self._last_completed_trace) >= 30
                and snap.lap_length_m >= 100.0
                and self._last_completed_trace[-1][0] >= snap.lap_length_m * 0.85
            )
            rec = PersonalBestRecord(
                track_name=snap.track_name,
                car_name=snap.car_name,
                best_lap_sec=snap.best_lap_time,
                lap_length_m=snap.lap_length_m,
                updated_at=time.time(),
                trace=self._last_completed_trace if has_valid_last else (rec.trace if (rec and rec.has_full_trace()) else []),
                brake_points=self._last_completed_brake_points if has_valid_last else (rec.brake_points if rec else []),
            )
            self._records[key] = rec
            self._save()
            self._new_pb_banner_until = snap.timestamp + 6.0

        # Track if car entered pits during this lap
        if snap.in_pits:
            self._entered_pits_this_lap = True

        # Record 20m distance-time sample & braking zones on valid moving lap
        if not snap.in_pits and snap.current_lap_time > 0.05 and snap.lap_dist_m >= 0.0:
            bucket = int(snap.lap_dist_m // SAMPLE_STEP_M) * SAMPLE_STEP_M
            if bucket not in self._active_trace:
                self._active_trace[bucket] = snap.current_lap_time
            self._record_brake_sample(snap)

        # Compute live Delta & Brake Cue vs saved PB
        if rec is None:
            return DeltaState(pb_sec=None, live_delta_sec=None, estimated_lap_sec=None)

        live_delta: Optional[float] = None
        est_lap: Optional[float] = None
        # Only show live Delta on a clean flying lap (never on outlaps from pits or right at start/finish wrap!)
        if (
            not snap.in_pits
            and not self._entered_pits_this_lap
            and snap.current_lap_time >= 1.5
            and snap.lap_dist_m >= 50.0
        ):
            pb_time_here = rec.lookup_time_at_dist(snap.lap_dist_m)
            if pb_time_here is not None:
                raw_delta = snap.current_lap_time - pb_time_here
                # Guard impossible start/finish wrap spikes (> +/- 35s)
                if abs(raw_delta) <= 35.0:
                    if self._ema_delta is None or abs(raw_delta - self._ema_delta) > 5.0:
                        self._ema_delta = raw_delta
                    else:
                        self._ema_delta = 0.65 * self._ema_delta + 0.35 * raw_delta
                    live_delta = self._ema_delta
                    est_lap = max(10.0, rec.best_lap_sec + live_delta)

        brake_cue = self._compute_brake_cue(snap, rec)

        return DeltaState(
            pb_sec=rec.best_lap_sec,
            live_delta_sec=live_delta,
            estimated_lap_sec=est_lap,
            just_set_new_pb=(snap.timestamp < self._new_pb_banner_until),
            brake_cue=brake_cue,
        )

    def _record_brake_sample(self, snap: OverlaySnapshot) -> None:
        if not self._in_brake_zone:
            if snap.brake_pedal >= 0.22 and snap.speed_kph >= 85.0:
                # Ignore tiny double-triggers within 85m of previous brake zone
                if self._active_brake_points:
                    prev_dist = self._active_brake_points[-1]["dist_m"]
                    if abs(snap.lap_dist_m - prev_dist) < 85.0:
                        return
                self._in_brake_zone = True
                self._current_bp = {
                    "dist_m": round(snap.lap_dist_m, 1),
                    "max_brake": round(snap.brake_pedal, 2),
                    "entry_kph": round(snap.speed_kph, 0),
                }
        else:
            if self._current_bp is not None and snap.brake_pedal > self._current_bp["max_brake"]:
                self._current_bp["max_brake"] = round(snap.brake_pedal, 2)
            if snap.brake_pedal < 0.08:
                self._close_current_brake_zone()

    def _close_current_brake_zone(self) -> None:
        if self._in_brake_zone and self._current_bp is not None:
            # Only save real corner braking zones (>= 40% peak brake), ignore tiny stability taps
            if self._current_bp["max_brake"] >= 0.40:
                self._active_brake_points.append(self._current_bp)
        self._in_brake_zone = False
        self._current_bp = None

    @staticmethod
    def _compute_brake_cue(snap: OverlaySnapshot, rec: PersonalBestRecord) -> BrakeCue:
        # Hide immediately if in pits, slow, already braking (>=25%), or no PB brake points
        if (
            snap.in_pits
            or snap.speed_kph < 75.0
            or snap.brake_pedal >= 0.25
            or snap.lap_length_m < 100.0
            or not rec.brake_points
        ):
            return BrakeCue(stage="idle")

        lap_len = snap.lap_length_m
        speed_mps = max(snap.speed_kph / 3.6, 15.0)
        best_d: Optional[float] = None
        best_bp: Optional[dict] = None

        for bp in rec.brake_points:
            d_ahead = (float(bp["dist_m"]) - snap.lap_dist_m) % lap_len
            if d_ahead <= 160.0:
                if best_d is None or d_ahead < best_d:
                    best_d = d_ahead
                    best_bp = bp

        if best_d is None or best_bp is None:
            return BrakeCue(stage="idle")

        eta = best_d / speed_mps
        target_pct = int(round(float(best_bp.get("max_brake", 0.85)) * 100))

        # Trigger BRAKE! right on the PB braking mark (<= 0.25s reaction lead or <= 18m)
        if eta <= 0.25 or best_d <= 18.0:
            return BrakeCue(stage="brake", dist_m=best_d, eta_sec=eta, target_brake_pct=target_pct, progress=1.0)
        # Trigger PREPARE countdown from 1.50s down to 0.25s
        if eta <= 1.50:
            prog = max(0.0, min(1.0, (1.50 - eta) / (1.50 - 0.25)))
            return BrakeCue(stage="prepare", dist_m=best_d, eta_sec=eta, target_brake_pct=target_pct, progress=prog)

        return BrakeCue(stage="idle")
