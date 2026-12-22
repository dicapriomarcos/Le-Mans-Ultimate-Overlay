"""Personal Best & Live Delta Overlay in authentic Le Mans Ultimate / FIA WEC HUD style."""
from __future__ import annotations

import math
import tkinter as tk
from typing import Callable, Optional

from src.overlays.theme import (
    BG_DARK,
    BG_PANEL,
    BORDER_SUBTLE,
    DELTA_GREEN,
    DELTA_RED,
    FONT_BOLD,
    FONT_MAIN,
    FONT_MONO,
    PB_PURPLE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    WEC_RED,
    class_badge_colors,
    load_positions,
    save_position,
)
from src.storage.pb_store import DeltaState
from src.telemetry.models import OverlaySnapshot, format_lap_time

DELTA_BAR_RANGE_SEC = 1.5  # Full bar width = +/- 1.5s


class DeltaOverlayWindow:
    """Shows saved Personal Best per (car, track), live Delta (+bar), Estimated & Last lap."""

    def __init__(
        self,
        root: tk.Tk,
        on_toggle_preview: Callable[[], None],
        on_reset_pb: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self.win = tk.Toplevel(root)
        self.win.title("LMU PB & Delta Overlay")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.93)
        self.win.configure(bg=BORDER_SUBTLE)

        x, y = load_positions()["delta"]
        self.win.geometry(f"370x132+{x}+{y}")

        self._drag_x = 0
        self._drag_y = 0
        self._visible = True

        # Outer 1px border
        self.border = tk.Frame(self.win, bg=BORDER_SUBTLE, padx=1, pady=1)
        self.border.pack(fill="both", expand=True)

        # WEC Crimson top accent bar (3px)
        self.accent_bar = tk.Frame(self.border, bg=WEC_RED, height=3)
        self.accent_bar.pack(fill="x")

        # Main dark carbon container
        self.inner = tk.Frame(self.border, bg=BG_DARK, padx=12, pady=7)
        self.inner.pack(fill="both", expand=True)

        # Row 1: Class badge + Car/Track title | Saved PB
        self.row_top = tk.Frame(self.inner, bg=BG_DARK)
        self.row_top.pack(fill="x")

        self.lbl_class = tk.Label(
            self.row_top,
            text="GTE",
            font=(FONT_BOLD, 9, "bold"),
            fg="#0C0F14",
            bg="#F58220",
            padx=6,
            pady=1,
        )
        self.lbl_class.pack(side="left", padx=(0, 7))

        self.lbl_combo = tk.Label(
            self.row_top,
            text="CIRCUIT DE LA SARTHE",
            font=(FONT_MAIN, 10, "bold"),
            fg=TEXT_MUTED,
            bg=BG_DARK,
        )
        self.lbl_combo.pack(side="left")

        self.lbl_pb = tk.Label(
            self.row_top,
            text="PB  --:--.---",
            font=(FONT_MONO, 11, "bold"),
            fg=PB_PURPLE,
            bg=BG_DARK,
        )
        self.lbl_pb.pack(side="right")

        # Row 2: Big Live Delta value
        self.lbl_delta = tk.Label(
            self.inner,
            text="+0.00",
            font=(FONT_MONO, 27, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_DARK,
        )
        self.lbl_delta.pack(pady=(2, 2))

        # Row 3: Smooth Canvas Delta Bar (left = red slower, right = green faster)
        self.bar_width = 342
        self.bar_height = 10
        self.canvas = tk.Canvas(
            self.inner,
            width=self.bar_width,
            height=self.bar_height,
            bg=BG_PANEL,
            highlightthickness=0,
        )
        self.canvas.pack(pady=(0, 6))
        mid = self.bar_width // 2
        self.bar_fill = self.canvas.create_rectangle(mid, 0, mid, self.bar_height, fill=DELTA_GREEN, outline="")
        self.canvas.create_line(mid, 0, mid, self.bar_height, fill="#48566E", width=2)

        # Row 4: Estimated Lap | Last Lap
        self.row_bot = tk.Frame(self.inner, bg=BG_DARK)
        self.row_bot.pack(fill="x")

        self.lbl_est = tk.Label(
            self.row_bot,
            text="EST  --:--.---",
            font=(FONT_MONO, 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_DARK,
        )
        self.lbl_est.pack(side="left")

        self.lbl_last = tk.Label(
            self.row_bot,
            text="ULT  --:--.---",
            font=(FONT_MONO, 10),
            fg=TEXT_MUTED,
            bg=BG_DARK,
        )
        self.lbl_last.pack(side="right")

        # Context menu
        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Alternar Modo Prueba / Posicionar", command=on_toggle_preview)
        self.menu.add_command(label="Borrar PB de este coche y pista", command=on_reset_pb)
        self.menu.add_separator()
        self.menu.add_command(label="Cerrar Overlays", command=on_quit)

        for w in (
            self.win, self.border, self.accent_bar, self.inner, self.row_top, self.row_bot,
            self.lbl_class, self.lbl_combo, self.lbl_pb, self.lbl_delta, self.canvas,
            self.lbl_est, self.lbl_last,
        ):
            w.bind("<Button-1>", self._on_drag_start)
            w.bind("<B1-Motion>", self._on_drag_motion)
            w.bind("<ButtonRelease-1>", self._on_drag_end)
            w.bind("<Button-3>", self._on_right_click)

    def _on_drag_start(self, event) -> None:
        self._drag_x = event.x_root - self.win.winfo_x()
        self._drag_y = event.y_root - self.win.winfo_y()

    def _on_drag_motion(self, event) -> None:
        nx = event.x_root - self._drag_x
        ny = event.y_root - self._drag_y
        self.win.geometry(f"+{nx}+{ny}")

    def _on_drag_end(self, _event) -> None:
        save_position("delta", self.win.winfo_x(), self.win.winfo_y())

    def _on_right_click(self, event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        except tk.TclError:
            pass
        finally:
            try:
                self.menu.grab_release()
            except tk.TclError:
                pass

    def set_visible(self, show: bool) -> None:
        if show and not self._visible:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self._visible = True
        elif not show and self._visible:
            self.win.withdraw()
            self._visible = False

    def _update_bar(self, delta_sec: Optional[float]) -> None:
        mid = self.bar_width // 2
        if delta_sec is None:
            self.canvas.coords(self.bar_fill, mid, 0, mid, self.bar_height)
            return

        clamped = max(-DELTA_BAR_RANGE_SEC, min(DELTA_BAR_RANGE_SEC, delta_sec))
        # Faster (negative delta) fills RIGHT in green; slower (positive delta) fills LEFT in red
        ratio = abs(clamped) / DELTA_BAR_RANGE_SEC
        px = int(ratio * mid)
        if clamped <= 0:
            self.canvas.coords(self.bar_fill, mid, 0, mid + px, self.bar_height)
            self.canvas.itemconfig(self.bar_fill, fill=DELTA_GREEN)
        else:
            self.canvas.coords(self.bar_fill, mid - px, 0, mid, self.bar_height)
            self.canvas.itemconfig(self.bar_fill, fill=DELTA_RED)

    def render(
        self,
        car_class: str,
        track_name: str,
        pb_sec: Optional[float],
        delta_sec: Optional[float],
        est_sec: Optional[float],
        last_sec: Optional[float],
        new_pb: bool = False,
    ) -> None:
        c_bg, c_fg = class_badge_colors(car_class)
        self.lbl_class.configure(text=(car_class.upper() if car_class else "LMU"), bg=c_bg, fg=c_fg)

        short_track = (track_name or "ESPERANDO LMU").upper()
        if len(short_track) > 20:
            short_track = short_track[:19] + "…"
        self.lbl_combo.configure(text=short_track)

        if new_pb:
            self.accent_bar.configure(bg=PB_PURPLE)
            self.lbl_pb.configure(text=f"★ NUEVO PB  {format_lap_time(pb_sec)}", fg=PB_PURPLE)
        else:
            self.accent_bar.configure(bg=WEC_RED)
            self.lbl_pb.configure(text=f"PB  {format_lap_time(pb_sec)}", fg=PB_PURPLE if pb_sec else TEXT_MUTED)

        if delta_sec is None:
            self.lbl_delta.configure(
                text="--.--" if pb_sec else "SIN PB",
                fg=TEXT_MUTED,
            )
        else:
            sign = "+" if delta_sec > 0.005 else ""
            color = DELTA_GREEN if delta_sec <= 0.0 else DELTA_RED
            self.lbl_delta.configure(text=f"{sign}{delta_sec:.2f} s", fg=color)

        self._update_bar(delta_sec)

        est_color = DELTA_GREEN if (delta_sec is not None and delta_sec <= 0.0) else TEXT_PRIMARY
        self.lbl_est.configure(text=f"EST  {format_lap_time(est_sec)}", fg=est_color if est_sec else TEXT_MUTED)
        self.lbl_last.configure(text=f"ULT  {format_lap_time(last_sec)}")

    def update_from_snapshot(
        self,
        snap: OverlaySnapshot,
        delta: DeltaState,
        preview: bool,
        preview_elapsed: float,
        startup_show: bool,
    ) -> None:
        if preview:
            # Smooth simulated oscillating delta (-0.65s green to +0.55s red)
            sim_delta = -0.60 * math.sin(preview_elapsed * 0.9)
            sim_pb = 206.432
            self.set_visible(True)
            self.render(
                car_class="HYPERCAR",
                track_name="CIRCUIT DE LA SARTHE",
                pb_sec=sim_pb,
                delta_sec=sim_delta,
                est_sec=sim_pb + sim_delta,
                last_sec=207.115,
                new_pb=False,
            )
        elif snap.connected and snap.in_realtime:
            self.set_visible(True)
            self.render(
                car_class=snap.car_class,
                track_name=snap.track_name,
                pb_sec=delta.pb_sec,
                delta_sec=delta.live_delta_sec,
                est_sec=delta.estimated_lap_sec,
                last_sec=snap.last_lap_time if snap.last_lap_time > 0 else None,
                new_pb=delta.just_set_new_pb,
            )
        else:
            self.set_visible(False)
