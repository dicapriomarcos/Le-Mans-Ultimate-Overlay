"""LMU Overlays - Standalone Ultra-Lightweight Overlay Suite for Le Mans Ultimate.

Runs in a single low-priority process with ZERO REST API calls and ZERO DirectX hooks:
- Flag Overlay: Full solid Yellow Flag ahead / Blue Flag behind (class, position, meters, seconds)
- PB & Live Delta Overlay: Automatic per-(car, track) Personal Best storage + 20m live Delta bar
"""
from __future__ import annotations

import argparse
import ctypes
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from src.overlays.brake_overlay import BrakeOverlayWindow
from src.overlays.delta_overlay import DeltaOverlayWindow
from src.overlays.flag_overlay import FlagOverlayWindow
from src.overlays.theme import PB_FILE, load_widget_settings, save_widget_settings
from src.storage.pb_store import PersonalBestTracker
from src.telemetry.lmu_reader import LMUOverlayReader
from src.telemetry.models import OverlaySnapshot

ICON_PATH = Path(__file__).resolve().parent / "assets" / "lmu_overlay.ico"


def _acquire_single_instance_lock() -> bool:
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, "Global\\LMU_Overlays_Suite_SingleInstance_v1")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            if handle:
                kernel32.CloseHandle(handle)
            return False
        globals()["_SINGLE_INSTANCE_MUTEX"] = handle
        return True
    except Exception:
        return True


def _set_below_normal_priority() -> None:
    try:
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.kernel32.SetPriorityClass(handle, 0x00004000)
    except Exception:
        pass


class LMUOverlayApp:
    def __init__(self, preview: bool = False) -> None:
        self.preview_mode = preview
        self._preview_start = time.time()
        self._startup_show_until = 0.0 if preview else time.time() + 4.5
        self._last_snap = OverlaySnapshot()
        self.enabled = load_widget_settings()

        self.reader = LMUOverlayReader()
        self.pb_tracker = PersonalBestTracker(PB_FILE)

        # Hidden Tk root hosting both independent overlay windows
        self.root = tk.Tk()
        self.root.withdraw()

        self.flag_overlay = FlagOverlayWindow(
            self.root,
            on_toggle_preview=self._toggle_preview,
            on_quit=self._quit,
        )
        self.delta_overlay = DeltaOverlayWindow(
            self.root,
            on_toggle_preview=self._toggle_preview,
            on_reset_pb=self._reset_current_pb,
            on_quit=self._quit,
        )
        self.brake_overlay = BrakeOverlayWindow(
            self.root,
            on_toggle_preview=self._toggle_preview,
            on_quit=self._quit,
        )

        self._after_id = self.root.after(100, self._tick)
        self._tray_icon = None
        self._hotkey_thread_id: int | None = None
        self._start_tray_icon()
        self._start_global_hotkey()

    def _start_global_hotkey(self) -> None:
        """Register native Windows Alt+O hotkey via RegisterHotKey (zero keyboard hooks, zero game lag)."""
        def _hotkey_loop():
            try:
                from ctypes import wintypes

                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                self._hotkey_thread_id = kernel32.GetCurrentThreadId()

                MOD_ALT = 0x0001
                MOD_NOREPEAT = 0x4000
                VK_O = 0x4F
                WM_HOTKEY = 0x0312
                HOTKEY_ID = 1

                if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_ALT | MOD_NOREPEAT, VK_O):
                    return

                msg = wintypes.MSG()
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        self.root.after(0, self._toggle_preview)

                user32.UnregisterHotKey(None, HOTKEY_ID)
            except Exception:
                pass

        threading.Thread(target=_hotkey_loop, daemon=True, name="lmu-hotkey").start()

    def _start_tray_icon(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw

            if ICON_PATH.exists():
                img = Image.open(ICON_PATH)
            else:
                img = Image.new("RGBA", (64, 64), (12, 15, 20, 255))
                draw = ImageDraw.Draw(img)
                draw.ellipse((6, 6, 58, 58), fill=(245, 197, 24, 255))

            def on_toggle(icon, item):
                self.root.after(0, self._toggle_preview)

            def on_toggle_widget(key: str):
                def _cb(icon, item):
                    self.root.after(0, lambda: self._toggle_widget(key))
                return _cb

            def on_reset_pb(icon, item):
                self.root.after(0, self._reset_current_pb)

            def on_exit(icon, item):
                self.root.after(0, self._quit)

            menu = pystray.Menu(
                pystray.MenuItem(
                    "Modo Prueba / Posicionar (Alt+O)",
                    on_toggle,
                    checked=lambda item: self.preview_mode,
                    default=True,
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(
                    "Banderas (Amarilla / Azul)",
                    on_toggle_widget("flag"),
                    checked=lambda item: self.enabled.get("flag", True),
                ),
                pystray.MenuItem(
                    "Mejor Vuelta (PB / Delta)",
                    on_toggle_widget("delta"),
                    checked=lambda item: self.enabled.get("delta", True),
                ),
                pystray.MenuItem(
                    "Asistente de Frenado (BRAKE!)",
                    on_toggle_widget("brake"),
                    checked=lambda item: self.enabled.get("brake", True),
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Borrar PB de este coche y pista", on_reset_pb),
                pystray.MenuItem("Cerrar LMU Overlays", on_exit),
            )
            self._tray_icon = pystray.Icon("lmu_overlays", img, "LMU Overlays (Alt+O para posicionar)", menu)
            threading.Thread(target=self._tray_icon.run, daemon=True, name="lmu-tray").start()
        except Exception:
            self._tray_icon = None

    def _toggle_widget(self, key: str) -> None:
        self.enabled[key] = not self.enabled.get(key, True)
        save_widget_settings(self.enabled)
        if self._tray_icon is not None:
            try:
                self._tray_icon.update_menu()
            except Exception:
                pass

    def _toggle_preview(self) -> None:
        self.preview_mode = not self.preview_mode
        self._preview_start = time.time()
        if self._hotkey_thread_id is not None:
            try:
                WM_QUIT = 0x0012
                ctypes.windll.user32.PostThreadMessageW(self._hotkey_thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._tray_icon is not None:
            try:
                self._tray_icon.update_menu()
            except Exception:
                pass

    def _reset_current_pb(self) -> None:
        if self._last_snap.track_name and self._last_snap.car_name:
            self.pb_tracker.reset_pb(self._last_snap.track_name, self._last_snap.car_name)

    def _quit(self) -> None:
        if getattr(self, "_after_id", None) is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
        if self._hotkey_thread_id is not None:
            try:
                WM_QUIT = 0x0012
                ctypes.windll.user32.PostThreadMessageW(self._hotkey_thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        self.reader.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _tick(self) -> None:
        now = time.time()
        snap = self.reader.read(now)
        self._last_snap = snap

        delta = self.pb_tracker.update(snap)
        preview_elapsed = now - self._preview_start
        startup_show = now < self._startup_show_until

        if self.enabled.get("flag", True):
            self.flag_overlay.update_from_snapshot(snap, self.preview_mode, preview_elapsed, startup_show)
        else:
            self.flag_overlay.set_visible(False)

        if self.enabled.get("delta", True):
            self.delta_overlay.update_from_snapshot(snap, delta, self.preview_mode, preview_elapsed, startup_show)
        else:
            self.delta_overlay.set_visible(False)

        if self.enabled.get("brake", True):
            self.brake_overlay.update_from_snapshot(snap, delta.brake_cue, self.preview_mode, preview_elapsed)
        else:
            self.brake_overlay.set_visible(False)

        self._after_id = self.root.after(50, self._tick)  # 20 Hz crisp brake & delta precision, <0.25% CPU

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    if not _acquire_single_instance_lock():
        sys.exit(0)
    _set_below_normal_priority()

    parser = argparse.ArgumentParser(description="LMU Overlays - Bandera Amarilla/Azul + PB Delta en tiempo real")
    parser.add_argument("--preview", action="store_true", help="Muestra ambos overlays en modo prueba para colocarlos")
    args = parser.parse_args()

    LMUOverlayApp(preview=args.preview).run()


if __name__ == "__main__":
    main()
