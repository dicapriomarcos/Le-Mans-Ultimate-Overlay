"""Personal Best Brake Point Assistant Overlay (LMU / WEC Style).

Auto-hides on straights and pops up as you approach each saved PB braking zone:
- PREPARE (amber countdown bar + meters + target PB peak brake %)
- BRAKE!  (solid WEC crimson red alert right at your PB braking point)
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from src.overlays.theme import (
    BG_DARK,
    BG_PANEL,
    BORDER_SUBTLE,
    FLAG_YELLOW,
    FONT_BOLD,
    FONT_MAIN,
    FONT_MONO,
    TEXT_MUTED,
    TEXT_PRIMARY,
    WEC_RED,
    load_positions,
    save_position,
)
from src.storage.pb_store import BrakeCue
from src.telemetry.models import OverlaySnapshot


class BrakeOverlayWindow:
    """Dedicated draggable Brake Assistant widget."""

    def __init__(
        self,
        root: tk.Tk,
        on_toggle_preview: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self.win = tk.Toplevel(root)
        self.win.title("LMU Brake Assistant")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.94)
        self.win.configure(bg=BORDER_SUBTLE)

        x, y = load_positions()["brake"]
        self.win.geometry(f"300x88+{x}+{y}")

        self._drag_x = 0
        self._drag_y = 0
        self._visible = True

        self.border = tk.Frame(self.win, bg=BORDER_SUBTLE, padx=2, pady=2)
        self.border.pack(fill="both", expand=True)

        self.inner = tk.Frame(self.border, bg=BG_DARK, padx=12, pady=6)
        self.inner.pack(fill="both", expand=True)

        # Top row: Main cue ("PREPARE" / "BRAKE!") + Distance / Target %
        self.row_top = tk.Frame(self.inner, bg=BG_DARK)
        self.row_top.pack(fill="x")

        self.lbl_cue = tk.Label(
            self.row_top,
            text="BRAKE!",
            font=(FONT_BOLD, 22, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_DARK,
        )
        self.lbl_cue.pack(side="left")

        self.right_box = tk.Frame(self.row_top, bg=BG_DARK)
        self.right_box.pack(side="right")

        self.lbl_dist = tk.Label(
            self.right_box,
            text="85 m",
            font=(FONT_MONO, 15, "bold"),
            fg=FLAG_YELLOW,
            bg=BG_DARK,
            anchor="e",
        )
        self.lbl_dist.pack(anchor="e")

        self.lbl_pct = tk.Label(
            self.right_box,
            text="PB 90%",
            font=(FONT_MAIN, 9, "bold"),
            fg=TEXT_MUTED,
            bg=BG_DARK,
            anchor="e",
        )
        self.lbl_pct.pack(anchor="e")

        # Bottom countdown progress bar
        self.bar_width = 272
        self.bar_height = 10
        self.canvas = tk.Canvas(
            self.inner,
            width=self.bar_width,
            height=self.bar_height,
            bg=BG_PANEL,
            highlightthickness=0,
        )
        self.canvas.pack(pady=(5, 0))
        self.bar_fill = self.canvas.create_rectangle(0, 0, 0, self.bar_height, fill=FLAG_YELLOW, outline="")

        # Context menu
        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Alternar Modo Prueba / Posicionar (Alt+O)", command=on_toggle_preview)
        self.menu.add_separator()
        self.menu.add_command(label="Cerrar Overlays", command=on_quit)

        for w in (
            self.win, self.border, self.inner, self.row_top, self.right_box,
            self.lbl_cue, self.lbl_dist, self.lbl_pct, self.canvas,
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
        save_position("brake", self.win.winfo_x(), self.win.winfo_y())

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

    def _apply_bg(self, bg: str) -> None:
        self.inner.configure(bg=bg)
        self.row_top.configure(bg=bg)
        self.right_box.configure(bg=bg)
        self.lbl_cue.configure(bg=bg)
        self.lbl_dist.configure(bg=bg)
        self.lbl_pct.configure(bg=bg)

    def render(self, cue: BrakeCue) -> None:
        if cue.stage == "brake":
            # Full bold WEC crimson red BRAKE! flash
            self.border.configure(bg="#FFFFFF")
            self._apply_bg(WEC_RED)
            self.lbl_cue.configure(text="BRAKE!", fg="#FFFFFF")
            self.lbl_dist.configure(text="¡YA!", fg="#FFFFFF")
            self.lbl_pct.configure(text=f"PB {cue.target_brake_pct}%", fg="#FFE5E5")
            self.canvas.configure(bg="#8A0400")
            self.canvas.coords(self.bar_fill, 0, 0, self.bar_width, self.bar_height)
            self.canvas.itemconfig(self.bar_fill, fill="#FFFFFF")
        else:
            # Approaching brake point (PREPARE countdown)
            self.border.configure(bg=FLAG_YELLOW)
            self._apply_bg(BG_DARK)
            self.lbl_cue.configure(text="PREPARE", fg=FLAG_YELLOW)
            dist_txt = f"{cue.dist_m:.0f} m" if cue.dist_m is not None else "-- m"
            self.lbl_dist.configure(text=dist_txt, fg=TEXT_PRIMARY)
            self.lbl_pct.configure(text=f"PB {cue.target_brake_pct}%", fg=TEXT_MUTED)
            self.canvas.configure(bg=BG_PANEL)
            fill_px = int(max(0.0, min(1.0, cue.progress)) * self.bar_width)
            self.canvas.coords(self.bar_fill, 0, 0, fill_px, self.bar_height)
            self.canvas.itemconfig(self.bar_fill, fill=FLAG_YELLOW)

    def update_from_snapshot(self, snap: OverlaySnapshot, cue: BrakeCue, preview: bool, preview_elapsed: float) -> None:
        if preview:
            # Alternate 2.4s PREPARE countdown -> 1.2s BRAKE! flash
            t = preview_elapsed % 3.6
            self.set_visible(True)
            if t < 2.4:
                prog = t / 2.4
                sim_dist = max(35.0, 175.0 * (1.0 - prog) + 35.0)
                self.render(BrakeCue(stage="prepare", dist_m=sim_dist, eta_sec=2.4 - t, target_brake_pct=92, progress=prog))
            else:
                self.render(BrakeCue(stage="brake", dist_m=10.0, eta_sec=0.1, target_brake_pct=92, progress=1.0))
        elif snap.connected and snap.in_realtime and cue.stage != "idle":
            self.set_visible(True)
            self.render(cue)
        else:
            self.set_visible(False)
