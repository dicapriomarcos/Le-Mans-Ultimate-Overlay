"""Unified Yellow Flag Ahead + Blue Flag Behind Overlay (LMU / WEC Style)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from src.overlays.theme import (
    BG_DARK,
    FLAG_BLUE,
    FLAG_YELLOW,
    FONT_BOLD,
    FONT_MAIN,
    FONT_MONO,
    TEXT_PRIMARY,
    load_positions,
    save_position,
)
from src.telemetry.models import OverlaySnapshot


class FlagOverlayWindow:
    """Single-slot Flag Overlay: full solid Yellow ahead OR full solid Blue behind."""

    def __init__(
        self,
        root: tk.Tk,
        on_toggle_preview: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self.win = tk.Toplevel(root)
        self.win.title("LMU Flag Overlay")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.94)
        self.win.configure(bg=BG_DARK)

        x, y = load_positions()["flag"]
        self.win.geometry(f"460x100+{x}+{y}")

        self._drag_x = 0
        self._drag_y = 0
        self._visible = True

        self.border = tk.Frame(self.win, bg=BG_DARK, padx=2, pady=2)
        self.border.pack(fill="both", expand=True)

        self.inner = tk.Frame(self.border, bg=FLAG_YELLOW, padx=14, pady=8)
        self.inner.pack(fill="both", expand=True)

        # Top row: Flag title + Sector / Direction
        self.top = tk.Frame(self.inner, bg=FLAG_YELLOW)
        self.top.pack(fill="x")

        self.lbl_badge = tk.Label(
            self.top,
            text="⚠  BANDERA AMARILLA",
            font=(FONT_BOLD, 12, "bold"),
            fg=BG_DARK,
            bg=FLAG_YELLOW,
        )
        self.lbl_badge.pack(side="left")

        self.lbl_right = tk.Label(
            self.top,
            text="SECTOR 2",
            font=(FONT_MAIN, 11, "bold"),
            fg=BG_DARK,
            bg=FLAG_YELLOW,
        )
        self.lbl_right.pack(side="right")

        # Bottom row: Class + Position chip | Meters | Seconds
        self.bot = tk.Frame(self.inner, bg=FLAG_YELLOW)
        self.bot.pack(fill="x", pady=(6, 0))

        self.lbl_class = tk.Label(
            self.bot,
            text="LMGT3 · P14",
            font=(FONT_BOLD, 12, "bold"),
            fg=FLAG_YELLOW,
            bg=BG_DARK,
            padx=10,
            pady=2,
        )
        self.lbl_class.pack(side="left", padx=(0, 14))

        self.lbl_dist = tk.Label(
            self.bot,
            text="340 m",
            font=(FONT_MONO, 25, "bold"),
            fg=BG_DARK,
            bg=FLAG_YELLOW,
        )
        self.lbl_dist.pack(side="left")

        self.lbl_eta = tk.Label(
            self.bot,
            text="4.8 s",
            font=(FONT_MONO, 21, "bold"),
            fg=BG_DARK,
            bg=FLAG_YELLOW,
        )
        self.lbl_eta.pack(side="right")

        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Alternar Modo Prueba / Posicionar", command=on_toggle_preview)
        self.menu.add_separator()
        self.menu.add_command(label="Cerrar Overlays", command=on_quit)

        for w in (
            self.win, self.border, self.inner, self.top, self.bot,
            self.lbl_badge, self.lbl_right, self.lbl_class, self.lbl_dist, self.lbl_eta,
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
        save_position("flag", self.win.winfo_x(), self.win.winfo_y())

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

    def _apply_theme(self, bg_color: str, fg_color: str, chip_bg: str, chip_fg: str) -> None:
        self.inner.configure(bg=bg_color)
        self.top.configure(bg=bg_color)
        self.bot.configure(bg=bg_color)
        self.lbl_badge.configure(fg=fg_color, bg=bg_color)
        self.lbl_right.configure(fg=fg_color, bg=bg_color)
        self.lbl_dist.configure(fg=fg_color, bg=bg_color)
        self.lbl_eta.configure(fg=fg_color, bg=bg_color)
        self.lbl_class.configure(fg=chip_fg, bg=chip_bg)

    def render(
        self,
        mode: str,
        right_label: str,
        dist_m: Optional[float],
        eta_s: Optional[float],
        car_class: Optional[str] = None,
        car_pos: Optional[int] = None,
        label: Optional[str] = None,
    ) -> None:
        pos_part = f" · P{car_pos}" if car_pos and car_pos > 0 else ""
        if mode == "blue":
            self._apply_theme(FLAG_BLUE, TEXT_PRIMARY, "#08172E", "#70D7FF")
            self.lbl_badge.configure(text=label or "◀  BANDERA AZUL ATRÁS")
            self.lbl_class.configure(text=f"{(car_class.upper() if car_class else 'RÁPIDO')}{pos_part}")
        else:
            self._apply_theme(FLAG_YELLOW, BG_DARK, BG_DARK, FLAG_YELLOW)
            self.lbl_badge.configure(text=label or "⚠  BANDERA AMARILLA")
            self.lbl_class.configure(text=f"{(car_class.upper() if car_class else 'PISTA')}{pos_part}")

        self.lbl_right.configure(text=right_label)

        if dist_m is None:
            self.lbl_dist.configure(text="DETRÁS" if mode == "blue" else "ADELANTE")
        elif dist_m <= 15.0:
            self.lbl_dist.configure(text="¡PEGADO!" if mode == "blue" else "¡EN ZONA!")
        else:
            self.lbl_dist.configure(text=f"{dist_m:.0f} m")

        if eta_s is None:
            self.lbl_eta.configure(text="-- s")
        elif eta_s <= 0.8:
            self.lbl_eta.configure(text="YA")
        else:
            self.lbl_eta.configure(text=f"{eta_s:.1f} s")

    def update_from_snapshot(self, snap: OverlaySnapshot, preview: bool, preview_elapsed: float, startup_show: bool) -> None:
        on_track = snap.connected and snap.in_realtime
        if preview:
            t = preview_elapsed % 10.0
            if t < 5.0:
                d = max(25.0, 500.0 - t * 90.0)
                self.set_visible(True)
                self.render("yellow", "SECTOR 2", d, d / 68.0, car_class="LMGT3", car_pos=14)
            else:
                d = max(20.0, 320.0 - (t - 5.0) * 58.0)
                self.set_visible(True)
                self.render("blue", "ATRÁS", d, d / 75.0, car_class="HYPERCAR", car_pos=1)
        elif on_track and snap.yellow_flag_sector and not snap.in_pits:
            self.set_visible(True)
            self.render(
                mode="yellow",
                right_label=f"SECTOR {snap.yellow_flag_sector}",
                dist_m=snap.yellow_flag_dist_m,
                eta_s=snap.yellow_flag_eta_sec,
                car_class=snap.yellow_flag_car_class,
                car_pos=snap.yellow_flag_car_pos,
            )
        elif (
            on_track
            and not snap.in_pits
            and (snap.blue_flag or (snap.fast_traffic_eta_sec is not None and snap.fast_traffic_eta_sec <= 5.5))
        ):
            self.set_visible(True)
            self.render(
                mode="blue",
                right_label="ATRÁS",
                dist_m=snap.fast_traffic_dist_m,
                eta_s=snap.fast_traffic_eta_sec,
                car_class=snap.fast_traffic_car_class,
                car_pos=snap.fast_traffic_car_pos,
            )
        else:
            self.set_visible(False)
