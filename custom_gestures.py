"""
Custom gesture configuration loader for FingerTips.

Users can edit `custom_gestures.json` in the FingerTips folder to map any
finger combination (T=Thumb, I=Index, M=Middle, R=Ring, P=Pinky) to a
Windows hotkey, URL, or shell command.
"""

from __future__ import annotations

import json
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional

import pyautogui


DEFAULT_CUSTOM_GESTURES: dict[str, dict[str, Any]] = {
    "I+R": {
        "label": "Custom: New Tab (Ctrl+T)",
        "action": "hotkey",
        "value": ["ctrl", "t"],
    },
    "T+I+P": {
        "label": "Custom: Task Manager",
        "action": "hotkey",
        "value": ["ctrl", "shift", "escape"],
    },
}


def get_custom_gestures_path(base_dir: Optional[Path] = None) -> Path:
    if base_dir is not None:
        return base_dir / "custom_gestures.json"
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "custom_gestures.json"
    return Path(__file__).resolve().parent / "custom_gestures.json"


def load_custom_gestures(base_dir: Optional[Path] = None) -> dict[str, dict[str, Any]]:
    """Load custom gestures from JSON, creating a starter file if none exists."""
    path = get_custom_gestures_path(base_dir)
    if not path.exists():
        try:
            path.write_text(json.dumps(DEFAULT_CUSTOM_GESTURES, indent=2), encoding="utf-8")
        except OSError:
            return dict(DEFAULT_CUSTOM_GESTURES)
        return dict(DEFAULT_CUSTOM_GESTURES)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k).upper(): v for k, v in data.items() if isinstance(v, dict)}
    except Exception:
        pass
    return dict(DEFAULT_CUSTOM_GESTURES)


def finger_signature(thumb: bool, index: bool, middle: bool, ring: bool, pinky: bool) -> str:
    """Return canonical signature like 'I+R' or 'T+I+P'."""
    parts = []
    if thumb:
        parts.append("T")
    if index:
        parts.append("I")
    if middle:
        parts.append("M")
    if ring:
        parts.append("R")
    if pinky:
        parts.append("P")
    return "+".join(parts)


def execute_custom_action(spec: dict[str, Any], open_chrome_fn: Callable[[Optional[str]], None]) -> str:
    """Execute a custom gesture action ('hotkey', 'url', or 'command')."""
    action = str(spec.get("action", "")).lower()
    value = spec.get("value")
    label = str(spec.get("label", "Custom Gesture"))

    try:
        if action == "hotkey" and isinstance(value, list) and value:
            pyautogui.hotkey(*[str(k) for k in value])
        elif action == "url" and isinstance(value, str) and value:
            open_chrome_fn(value)
        elif action == "command" and isinstance(value, str) and value:
            subprocess.Popen(value, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif action == "text" and isinstance(value, str):
            pyautogui.write(value)
        else:
            webbrowser.open(str(value)) if isinstance(value, str) and value.startswith("http") else None
    except Exception:
        pass
    return label
