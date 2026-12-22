"""Unit tests for LMU Overlays (PB storage, live delta interpolation, formatting)."""
from __future__ import annotations

from pathlib import Path

from src.storage.pb_store import PersonalBestTracker
from src.telemetry.models import OverlaySnapshot, format_lap_time


def test_format_lap_time():
    assert format_lap_time(206.432) == "3:26.432"
    assert format_lap_time(None) == "--:--.---"
    assert format_lap_time(0.0) == "--:--.---"


def test_pb_saved_per_car_and_track_and_live_delta(tmp_path: Path):
    store_file = tmp_path / "personal_bests.json"
    tracker = PersonalBestTracker(store_file)

    # Simulate full Lap 1 on Circuit de la Sarthe with Ferrari 499P (200s lap, 1000m simplified, 50 samples = every 20m)
    for step in range(0, 50):
        dist = step * 20.0
        snap = OverlaySnapshot(
            timestamp=float(step),
            connected=True,
            track_name="Circuit de la Sarthe",
            car_name="Ferrari 499P #50",
            car_class="Hypercar",
            lap=1,
            lap_dist_m=dist,
            lap_length_m=1000.0,
            current_lap_time=step * 4.0,
            lap_valid=True,
        )
        tracker.update(snap)

    # Cross finish line to Lap 2 with last_lap_time = 200.0s AND best_lap_time = 200.0s -> saved as PB WITH full trace!
    delta_l2 = tracker.update(
        OverlaySnapshot(
            timestamp=52.0,
            connected=True,
            track_name="Circuit de la Sarthe",
            car_name="Ferrari 499P #50",
            car_class="Hypercar",
            lap=2,
            lap_dist_m=10.0,
            lap_length_m=1000.0,
            current_lap_time=0.5,
            last_lap_time=200.0,
            best_lap_time=200.0,
            lap_valid=True,
        )
    )
    assert delta_l2.pb_sec == 200.0
    assert delta_l2.just_set_new_pb is True
    assert store_file.exists()
    saved_rec = tracker.get_pb("Circuit de la Sarthe", "Ferrari 499P #50")
    assert saved_rec is not None and len(saved_rec.trace) == 49 and saved_rec.has_full_trace()

    # Reload from disk in a fresh tracker (simulating next day!) -> PB persists per (track, car)
    tracker2 = PersonalBestTracker(store_file)
    # At 500m, PB was 100.0s. If we arrive at 99.2s -> live delta = -0.80s (FASTER!)
    delta_live = tracker2.update(
        OverlaySnapshot(
            timestamp=50.0,
            connected=True,
            track_name="Circuit de la Sarthe",
            car_name="Ferrari 499P #50",
            car_class="Hypercar",
            lap=1,
            lap_dist_m=500.0,
            lap_length_m=1000.0,
            current_lap_time=99.2,
            lap_valid=True,
        )
    )
    assert delta_live.pb_sec == 200.0
    assert delta_live.live_delta_sec is not None
    assert abs(delta_live.live_delta_sec - (-0.8)) < 0.05
    assert delta_live.estimated_lap_sec is not None
    assert abs(delta_live.estimated_lap_sec - 199.2) < 0.05

    # Different car on same track has its own separate PB (None yet)
    delta_other_car = tracker2.update(
        OverlaySnapshot(
            timestamp=60.0,
            connected=True,
            track_name="Circuit de la Sarthe",
            car_name="Porsche 911 GT3 R",
            car_class="LMGT3",
            lap=1,
            lap_dist_m=300.0,
            lap_length_m=1000.0,
            current_lap_time=65.0,
            lap_valid=True,
        )
    )
    assert delta_other_car.pb_sec is None


def test_pb_updates_over_previous_session_even_if_best_lap_arrives_late(tmp_path: Path):
    store_file = tmp_path / "personal_bests.json"
    t1 = PersonalBestTracker(store_file)

    # Session 1 sets PB = 112.0s (50 samples = full lap)
    for step in range(0, 50):
        t1.update(
            OverlaySnapshot(
                timestamp=float(step),
                connected=True,
                track_name="Circuit de Barcelona",
                car_name="Proton Racing 2024 #88:LM",
                lap=1,
                lap_dist_m=step * 20.0,
                lap_length_m=1000.0,
                current_lap_time=step * 2.24,
            )
        )
    t1.update(
        OverlaySnapshot(
            timestamp=52.0,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Proton Racing 2024 #88:LM",
            lap=2,
            lap_dist_m=10.0,
            lap_length_m=1000.0,
            current_lap_time=0.4,
            last_lap_time=112.0,
        )
    )
    assert t1.get_pb("Circuit de Barcelona", "Proton Racing 2024 #88:LM").best_lap_sec == 112.0

    # Session 2 beats PB with 110.5s (even if lap_valid flickered False on one tick and mBestLapTime updates 1 tick after lap increment)
    t2 = PersonalBestTracker(store_file)
    for step in range(0, 50):
        t2.update(
            OverlaySnapshot(
                timestamp=100.0 + step,
                connected=True,
                track_name="Circuit de Barcelona",
                car_name="Proton Racing 2024 #88:LM",
                lap=1,
                lap_dist_m=step * 20.0,
                lap_length_m=1000.0,
                current_lap_time=step * 2.21,
                lap_valid=(step != 1),
            )
        )
    # Tick at line crossing before mLastLapTime updates
    t2.update(
        OverlaySnapshot(
            timestamp=152.0,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Proton Racing 2024 #88:LM",
            lap=2,
            lap_dist_m=15.0,
            lap_length_m=1000.0,
            current_lap_time=0.4,
            last_lap_time=0.0,
            best_lap_time=0.0,
        )
    )
    # Next tick LMU publishes best_lap_time = 110.5s -> MUST update stored PB + trace!
    d = t2.update(
        OverlaySnapshot(
            timestamp=152.2,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Proton Racing 2024 #88:LM",
            lap=2,
            lap_dist_m=30.0,
            lap_length_m=1000.0,
            current_lap_time=0.6,
            last_lap_time=110.5,
            best_lap_time=110.5,
        )
    )
    assert d.pb_sec == 110.5
    assert d.just_set_new_pb is True
    updated = t2.get_pb("Circuit de Barcelona", "Proton Racing 2024 #88:LM")
    assert updated is not None and updated.best_lap_sec == 110.5 and len(updated.trace) == 49


def test_brake_point_recording_and_live_brake_cue(tmp_path: Path):
    store_file = tmp_path / "personal_bests.json"
    tracker = PersonalBestTracker(store_file)

    # Record a full PB lap with a hard braking zone starting at 500m (peak 90% brake)
    for step in range(0, 50):
        dist = step * 20.0
        braking = 0.90 if dist == 500.0 else 0.0
        tracker.update(
            OverlaySnapshot(
                timestamp=float(step),
                connected=True,
                track_name="Circuit de Barcelona",
                car_name="Ferrari 296 GT3",
                lap=1,
                lap_dist_m=dist,
                lap_length_m=1000.0,
                speed_kph=220.0,
                brake_pedal=braking,
                current_lap_time=step * 2.0,
            )
        )
    # Complete PB lap
    tracker.update(
        OverlaySnapshot(
            timestamp=52.0,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Ferrari 296 GT3",
            lap=2,
            lap_dist_m=10.0,
            lap_length_m=1000.0,
            speed_kph=220.0,
            current_lap_time=0.5,
            last_lap_time=100.0,
        )
    )
    rec = tracker.get_pb("Circuit de Barcelona", "Ferrari 296 GT3")
    assert rec is not None and len(rec.brake_points) == 1
    assert rec.brake_points[0]["dist_m"] == 500.0

    # At 440m (60m before 500m at 216 km/h = 60 m/s -> 1.00s away) -> PREPARE!
    d_prep = tracker.update(
        OverlaySnapshot(
            timestamp=60.0,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Ferrari 296 GT3",
            lap=2,
            lap_dist_m=440.0,
            lap_length_m=1000.0,
            speed_kph=216.0,
            current_lap_time=40.0,
        )
    )
    assert d_prep.brake_cue.stage == "prepare"
    assert d_prep.brake_cue.target_brake_pct == 90

    # At 490m (10m before 500m -> 0.16s away) -> BRAKE!
    d_brake = tracker.update(
        OverlaySnapshot(
            timestamp=61.0,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Ferrari 296 GT3",
            lap=2,
            lap_dist_m=490.0,
            lap_length_m=1000.0,
            speed_kph=216.0,
            current_lap_time=40.8,
        )
    )
    assert d_brake.brake_cue.stage == "brake"

    # Once driver hits brake pedal (>=30%), widget hides immediately!
    d_braking = tracker.update(
        OverlaySnapshot(
            timestamp=61.2,
            connected=True,
            track_name="Circuit de Barcelona",
            car_name="Ferrari 296 GT3",
            lap=2,
            lap_dist_m=495.0,
            lap_length_m=1000.0,
            speed_kph=200.0,
            brake_pedal=0.80,
            current_lap_time=41.0,
        )
    )
    assert d_braking.brake_cue.stage == "idle"


