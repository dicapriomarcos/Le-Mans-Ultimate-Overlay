"""Direct zero-copy native `LMU_Data` Shared Memory reader for overlays.

Zero REST calls, zero hooks, <0.2% CPU overhead so Le Mans Ultimate stays at max FPS.
"""
from __future__ import annotations

import math
from typing import Optional

from src.telemetry.models import OverlaySnapshot


def _decode(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip()


def _class_speed_rank(car_class: str) -> int:
    c = car_class.lower()
    if any(k in c for k in ("hyper", "lmh", "lmdh", "lmp1")):
        return 1
    if "lmp2" in c:
        return 2
    if "lmp3" in c:
        return 3
    if any(k in c for k in ("gt3", "lmgt3", "gte", "gt")):
        return 4
    return 5


class LMUOverlayReader:
    """Reads native `LMU_Data` Shared Memory directly with zero copy."""

    def __init__(self) -> None:
        self._mm = None
        # Smooth dead-reckoning state for 5 Hz scoring.mLapDist using 100 Hz telemetry speed
        self._last_raw_dist: float = -1.0
        self._last_sync_et: float = 0.0
        self._last_lap_start_et: float = -1.0

    def _ensure_open(self) -> bool:
        if self._mm is not None:
            return True
        try:
            from src.telemetry.pylmu import lmu_data
            from src.telemetry.pylmu.lmu_mmap import MMapControl

            mm = MMapControl(lmu_data.LMUConstants.LMU_SHARED_MEMORY_FILE, lmu_data.LMUObjectOut)
            mm.create(access_mode=1)  # Direct read, zero buffer copy
            self._mm = mm
            return True
        except Exception:
            self._mm = None
            return False

    def close(self) -> None:
        if self._mm is not None:
            try:
                self._mm.close()
            except Exception:
                pass
            self._mm = None

    def read(self, now: float) -> OverlaySnapshot:
        if not self._ensure_open() or self._mm is None:
            return OverlaySnapshot(timestamp=now, connected=False)

        try:
            data = self._mm.data
            info = data.scoring.scoringInfo
            tele = data.telemetry
            num_veh = int(info.mNumVehicles)
            if num_veh <= 0:
                return OverlaySnapshot(timestamp=now, connected=False)

            count_s = min(num_veh, len(data.scoring.vehScoringInfo))
            vehicles_s = [data.scoring.vehScoringInfo[i] for i in range(count_s)]
            player_s = next((v for v in vehicles_s if v.mIsPlayer), None)
            if player_s is None:
                return OverlaySnapshot(timestamp=now, connected=False)

            player_t = None
            if tele.playerHasVehicle and 0 <= int(tele.playerVehicleIdx) < len(tele.telemInfo):
                player_t = tele.telemInfo[int(tele.playerVehicleIdx)]
            else:
                count_t = min(int(tele.activeVehicles), len(tele.telemInfo))
                player_t = next((tele.telemInfo[i] for i in range(count_t) if tele.telemInfo[i].mID == player_s.mID), None)
            if player_t is None:
                return OverlaySnapshot(timestamp=now, connected=False)

            vx, vy, vz = player_t.mLocalVel.x, player_t.mLocalVel.y, player_t.mLocalVel.z
            speed_mps = math.sqrt(vx * vx + vy * vy + vz * vz)
            speed_kph = speed_mps * 3.6
            lap_len = float(info.mLapDist)
            raw_dist = max(0.0, float(player_s.mLapDist))
            elapsed_et = float(player_t.mElapsedTime)
            lap_start_et = float(player_t.mLapStartET)
            cur_lap_time = max(0.0, elapsed_et - lap_start_et)

            # Guard start/finish wrap lag: scoring.mLapDist can lag 200ms behind telemetry.mLapStartET
            if 0.0 <= cur_lap_time < 1.5 and raw_dist > 300.0:
                raw_dist = 0.0

            # Smooth dead-reckoning between 5 Hz scoring updates (matches TinyPedal position sync)
            if abs(lap_start_et - self._last_lap_start_et) > 0.5:
                self._last_lap_start_et = lap_start_et
                self._last_raw_dist = raw_dist
                self._last_sync_et = elapsed_et
                player_dist = raw_dist
            elif abs(raw_dist - self._last_raw_dist) > 0.05:
                self._last_raw_dist = raw_dist
                self._last_sync_et = elapsed_et
                player_dist = raw_dist
            else:
                dt = max(0.0, min(0.35, elapsed_et - self._last_sync_et))
                player_dist = raw_dist + speed_mps * dt
                if lap_len > 100.0 and player_dist > lap_len:
                    player_dist = lap_len

            player_class = _decode(player_s.mVehicleClass)

            # Yellow Flag ahead (disappears immediately once you pass the incident!)
            raw_yellow_sector: Optional[int] = None
            for s_idx in range(3):
                if info.mSectorFlag[s_idx] == 1:
                    raw_yellow_sector = s_idx + 1
                    break

            yellow_sector: Optional[int] = None
            yellow_dist_m: Optional[float] = None
            yellow_eta_sec: Optional[float] = None
            yellow_car_class: Optional[str] = None
            yellow_car_pos: Optional[int] = None

            if raw_yellow_sector is not None and lap_len > 100.0:
                best_inc_ahead: Optional[float] = None
                has_inc_behind = False
                max_ahead_m = min(1200.0, lap_len * 0.45)

                for v in vehicles_s:
                    if v.mID == player_s.mID or v.mInPits:
                        continue
                    cvx, cvy, cvz = v.mLocalVel.x, v.mLocalVel.y, v.mLocalVel.z
                    car_kph = math.sqrt(cvx * cvx + cvy * cvy + cvz * cvz) * 3.6
                    v_sec = 3 if int(v.mSector) == 0 else int(v.mSector)
                    if (car_kph < 55.0) or (v_sec == raw_yellow_sector and car_kph < 105.0):
                        d_ahead = (float(v.mLapDist) - player_dist) % lap_len
                        d_behind = (player_dist - float(v.mLapDist)) % lap_len
                        if 8.0 <= d_ahead <= max_ahead_m:
                            if best_inc_ahead is None or d_ahead < best_inc_ahead:
                                best_inc_ahead = d_ahead
                                yellow_car_class = _decode(v.mVehicleClass) or None
                                yellow_car_pos = int(v.mPlace) if int(v.mPlace) > 0 else None
                        elif 0.0 <= d_behind <= 1200.0:
                            # Incident is already behind us -> we passed it!
                            has_inc_behind = True

                if best_inc_ahead is not None:
                    yellow_sector = raw_yellow_sector
                    yellow_dist_m = best_inc_ahead
                elif not has_inc_behind:
                    # Only show sector fallback if we are approaching the start of the yellow sector (<= 900m ahead)
                    cur_sec = 3 if int(player_s.mSector) == 0 else int(player_s.mSector)
                    if cur_sec != raw_yellow_sector:
                        sec_start_pct = {1: 0.0, 2: 1.0 / 3.0, 3: 2.0 / 3.0}[raw_yellow_sector]
                        d_sec = ((sec_start_pct * lap_len) - player_dist) % lap_len
                        if 8.0 <= d_sec <= 900.0:
                            yellow_sector = raw_yellow_sector
                            yellow_dist_m = d_sec

                if yellow_sector is not None and yellow_dist_m is not None:
                    ref_mps = max(speed_kph / 3.6, 38.0)
                    yellow_eta_sec = yellow_dist_m / ref_mps

            # Blue Flag / Fast Multiclass Traffic behind
            ft_dist_m: Optional[float] = None
            ft_eta_sec: Optional[float] = None
            ft_class: Optional[str] = None
            ft_pos: Optional[int] = None

            if lap_len > 100.0 and not player_s.mInPits:
                player_rank = _class_speed_rank(player_class)
                best_eta: Optional[float] = None
                for v in vehicles_s:
                    if v.mID == player_s.mID or v.mInPits:
                        continue
                    v_class = _decode(v.mVehicleClass)
                    v_rank = _class_speed_rank(v_class)
                    if (v_rank < player_rank) or (v.mTotalLaps > player_s.mTotalLaps):
                        d_behind = (player_dist - float(v.mLapDist)) % lap_len
                        if 8.0 <= d_behind <= 650.0:
                            cvx, cvy, cvz = v.mLocalVel.x, v.mLocalVel.y, v.mLocalVel.z
                            car_mps = max(math.sqrt(cvx * cvx + cvy * cvy + cvz * cvz), 42.0)
                            eta = d_behind / car_mps
                            if eta <= 7.5 and (best_eta is None or eta < best_eta):
                                best_eta = eta
                                ft_dist_m = d_behind
                                ft_eta_sec = eta
                                ft_class = v_class or "Rápido"
                                ft_pos = int(v.mPlace) if int(v.mPlace) > 0 else None

            # Use mTotalLaps from scoring so lap increments stay 100% in sync with mLastLapTime
            lap_num = int(player_s.mTotalLaps) + 1

            return OverlaySnapshot(
                timestamp=now,
                connected=True,
                in_realtime=bool(info.mInRealtime),
                track_name=_decode(info.mTrackName) or _decode(player_t.mTrackName),
                car_name=_decode(player_t.mVehicleName),
                car_class=player_class,
                in_pits=bool(player_s.mInPits),
                speed_kph=speed_kph,
                brake_pedal=max(0.0, min(1.0, float(player_t.mUnfilteredBrake))),
                lap=lap_num,
                lap_start_et=lap_start_et,
                lap_dist_m=player_dist,
                lap_length_m=lap_len,
                current_lap_time=cur_lap_time,
                last_lap_time=max(0.0, float(player_s.mLastLapTime)),
                best_lap_time=max(0.0, float(player_s.mBestLapTime)),
                lap_valid=(int(player_s.mCountLapFlag) == 2),
                yellow_flag_sector=yellow_sector,
                yellow_flag_dist_m=yellow_dist_m,
                yellow_flag_eta_sec=yellow_eta_sec,
                yellow_flag_car_class=yellow_car_class,
                yellow_flag_car_pos=yellow_car_pos,
                blue_flag=(int(player_s.mFlag) == 6),
                fast_traffic_dist_m=ft_dist_m,
                fast_traffic_eta_sec=ft_eta_sec,
                fast_traffic_car_class=ft_class,
                fast_traffic_car_pos=ft_pos,
            )
        except Exception:
            self.close()
            return OverlaySnapshot(timestamp=now, connected=False)
