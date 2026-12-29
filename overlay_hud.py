"""
Tkinter-based on-screen overlays for FingerTips:
  1. On-screen Gesture Indicator pill (click-through, top-center)
  2. Virtual Buttons toolbar (non-focus-stealing clickable buttons)
  3. Air Keyboard (non-focus-stealing QWERTY keyboard)
  4. Air Drawing canvas (transparent click-through screen overlay)
"""

from __future__ import annotations

import ctypes
import queue
import tkinter as tk
from typing import Callable, Optional

import pyautogui


GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000


def _apply_win_ex_style(win: tk.Misc, flags: int) -> None:
    """Apply extended Windows window styles (click-through / no-activate)."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        if not hwnd:
            hwnd = win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | flags)
    except Exception:
        pass


class OverlayManager:
    """Manages all Tkinter overlays on the main UI thread via a thread-safe queue."""

    def __init__(self, callbacks: dict[str, Callable[[], None]]) -> None:
        self.callbacks = callbacks
        self.cmd_queue: queue.Queue[tuple] = queue.Queue()

        self.root = tk.Tk()
        self.root.withdraw()

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()

        # 1. Gesture Indicator Pill
        self.indicator_win = tk.Toplevel(self.root)
        self.indicator_win.overrideredirect(True)
        self.indicator_win.attributes("-topmost", True)
        self.indicator_win.attributes("-alpha", 0.86)
        self.indicator_win.configure(bg="#111827")
        pill_w, pill_h = 390, 34
        self.indicator_win.geometry(f"{pill_w}x{pill_h}+{(self.screen_w - pill_w) // 2}+10")

        self.indicator_label = tk.Label(
            self.indicator_win,
            text="AIR MOUSE | Ready",
            fg="#34d399",
            bg="#111827",
            font=("Segoe UI", 10, "bold"),
            padx=12,
        )
        self.indicator_label.pack(fill="both", expand=True)
        _apply_win_ex_style(self.indicator_win, WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)

        # 2. Virtual Buttons Toolbar (hidden by default, toggleable)
        self.vbuttons_win = tk.Toplevel(self.root)
        self.vbuttons_win.overrideredirect(True)
        self.vbuttons_win.attributes("-topmost", True)
        self.vbuttons_win.attributes("-alpha", 0.92)
        self.vbuttons_win.configure(bg="#0f172a", padx=6, pady=6)
        btn_specs = [
            ("Copy", "copy", "#1e293b"),
            ("Paste", "paste", "#1e293b"),
            ("Vol -", "vol_down", "#1e293b"),
            ("Vol +", "vol_up", "#1e293b"),
            ("Keyboard", "toggle_keyboard", "#1d4ed8"),
            ("Air Draw", "toggle_draw", "#0f766e"),
            ("Clear", "clear_draw", "#334155"),
            ("Pause", "toggle_pause", "#b45309"),
            ("Lock", "lock", "#991b1b"),
            ("Sleep", "sleep", "#7f1d1d"),
            ("Quit", "quit", "#450a0a"),
        ]
        for text, cb_key, bg in btn_specs:
            b = tk.Button(
                self.vbuttons_win,
                text=text,
                bg=bg,
                fg="#f8fafc",
                activebackground="#38bdf8",
                activeforeground="#0f172a",
                relief="flat",
                font=("Segoe UI", 9, "bold"),
                padx=10,
                pady=6,
                command=lambda k=cb_key: self._invoke(k),
            )
            b.pack(side="left", padx=3)
        self.vbuttons_win.update_idletasks()
        vb_w = self.vbuttons_win.winfo_reqwidth()
        self.vbuttons_win.geometry(f"+{(self.screen_w - vb_w) // 2}+52")
        _apply_win_ex_style(self.vbuttons_win, WS_EX_NOACTIVATE)
        self.vbuttons_win.withdraw()

        # 3. Air Keyboard (hidden by default, toggleable)
        self.kbd_win = tk.Toplevel(self.root)
        self.kbd_win.overrideredirect(True)
        self.kbd_win.attributes("-topmost", True)
        self.kbd_win.attributes("-alpha", 0.94)
        self.kbd_win.configure(bg="#0b1120", padx=8, pady=8)
        self.shift_active = False
        self._build_keyboard()
        self.kbd_win.update_idletasks()
        kw = self.kbd_win.winfo_reqwidth()
        kh = self.kbd_win.winfo_reqheight()
        self.kbd_win.geometry(f"+{(self.screen_w - kw) // 2}+{self.screen_h - kh - 70}")
        _apply_win_ex_style(self.kbd_win, WS_EX_NOACTIVATE)
        self.kbd_win.withdraw()

        # 4. Air Drawing Canvas (transparent click-through overlay)
        self.draw_win = tk.Toplevel(self.root)
        self.draw_win.overrideredirect(True)
        self.draw_win.attributes("-topmost", True)
        self.draw_win.geometry(f"{self.screen_w}x{self.screen_h}+0+0")
        self.draw_win.configure(bg="#010101")
        self.draw_win.attributes("-transparentcolor", "#010101")
        self.draw_canvas = tk.Canvas(
            self.draw_win,
            width=self.screen_w,
            height=self.screen_h,
            bg="#010101",
            highlightthickness=0,
        )
        self.draw_canvas.pack(fill="both", expand=True)
        _apply_win_ex_style(self.draw_win, WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
        self.draw_win.withdraw()
        self._last_draw_pt: Optional[tuple[int, int]] = None
        self._last_status: tuple[str, bool, bool] = ("", False, True)

        self.root.after(16, self._poll)

    def _invoke(self, key: str) -> None:
        cb = self.callbacks.get(key)
        if cb is not None:
            cb()

    def _build_keyboard(self) -> None:
        rows = [
            ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACK"],
            ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
            ["a", "s", "d", "f", "g", "h", "j", "k", "l", "ENTER"],
            ["SHIFT", "z", "x", "c", "v", "b", "n", "m", ",", ".", "?"],
            ["SPACE", "CLOSE"],
        ]
        for row in rows:
            frame = tk.Frame(self.kbd_win, bg="#0b1120")
            frame.pack(pady=3)
            for key in row:
                width = 4
                if key == "SPACE":
                    width = 24
                elif key in ("BACK", "ENTER", "SHIFT", "CLOSE"):
                    width = 7
                bg = "#1e293b" if key not in ("CLOSE", "ENTER") else ("#991b1b" if key == "CLOSE" else "#0f766e")
                btn = tk.Button(
                    frame,
                    text=key.upper() if len(key) == 1 else key,
                    width=width,
                    height=2,
                    bg=bg,
                    fg="#f8fafc",
                    activebackground="#38bdf8",
                    activeforeground="#0f172a",
                    relief="flat",
                    font=("Segoe UI", 10, "bold"),
                    command=lambda k=key: self._on_key(k),
                )
                btn.pack(side="left", padx=2)

    def _on_key(self, key: str) -> None:
        if key == "CLOSE":
            self._invoke("toggle_keyboard")
            return
        if key == "SHIFT":
            self.shift_active = not self.shift_active
            return
        if key == "SPACE":
            pyautogui.press("space")
            return
        if key == "BACK":
            pyautogui.press("backspace")
            return
        if key == "ENTER":
            pyautogui.press("enter")
            return

        ch = key.upper() if self.shift_active else key
        pyautogui.write(ch)
        if self.shift_active:
            self.shift_active = False

    def post(self, *args) -> None:
        self.cmd_queue.put(args)

    def _poll(self) -> None:
        try:
            while True:
                msg = self.cmd_queue.get_nowait()
                kind = msg[0]
                if kind == "status":
                    _, text, paused, visible = msg
                    state_tuple = (text, paused, visible)
                    if state_tuple != self._last_status:
                        prev_text, prev_paused, prev_vis = self._last_status
                        self._last_status = state_tuple
                        if text != prev_text or paused != prev_paused:
                            color = "#f59e0b" if paused else "#34d399"
                            self.indicator_label.configure(text=text, fg=color)
                        if visible != prev_vis:
                            if visible:
                                self.indicator_win.deiconify()
                            else:
                                self.indicator_win.withdraw()
                elif kind == "vbuttons":
                    if msg[1]:
                        self.vbuttons_win.deiconify()
                    else:
                        self.vbuttons_win.withdraw()
                elif kind == "keyboard":
                    if msg[1]:
                        self.kbd_win.deiconify()
                    else:
                        self.kbd_win.withdraw()
                elif kind == "draw_visible":
                    if msg[1]:
                        self.draw_win.deiconify()
                    else:
                        self.draw_win.withdraw()
                        self._last_draw_pt = None
                elif kind == "draw_pt":
                    _, x, y = msg
                    if self._last_draw_pt is not None:
                        lx, ly = self._last_draw_pt
                        self.draw_canvas.create_line(
                            lx, ly, x, y, fill="#22d3ee", width=4, capstyle=tk.ROUND, smooth=True
                        )
                    self._last_draw_pt = (x, y)
                elif kind == "draw_lift":
                    self._last_draw_pt = None
                elif kind == "draw_clear":
                    self.draw_canvas.delete("all")
                    self._last_draw_pt = None
                elif kind == "quit":
                    self.root.quit()
                    return
        except queue.Empty:
            pass
        self.root.after(16, self._poll)

    def run(self) -> None:
        self.root.mainloop()
