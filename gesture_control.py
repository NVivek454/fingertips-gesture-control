"""
FingerTips — Control Windows using hand gestures via your built-in webcam.

Controls:
  - 1 finger up (Index)                   : Move cursor
  - Index + Thumb (single touch)          : Right click
  - Index + Thumb (double touch)          : Left click (auto double-clicks on Desktop/Explorer)
  - Index + Thumb (hold)                  : Click and drag (release to drop)
  - Middle + Thumb (touch)                : Double-click (open app / folder)
  - 2 fingers up (Index + Middle, up/down): Scroll up / down
  - Little finger (Pinky) up alone        : Open YouTube in Chrome
  - Thumb finger out/up alone             : Open Movierulz in Chrome
  - Reverse thumb (Thumbs down) alone     : Open WhatsApp (Desktop or Web)
  - Middle finger up alone                : Open Chrome
  - 3 fingers up (Index+Middle+Ring)     : Show / Toggle Desktop (Win + D)
  - Index + Pinky up (Rock sign)          : Switch Window (Alt + Tab)
  - Middle + Ring + Pinky up              : Screenshot Snip (Win + Shift + S)
  - Open hand wave ("Tata" side-to-side)  : Close active tab or app
  - Closed fist (hold briefly)            : Pause / resume tracking
  - Thumb + Pinky out (Shaka, hold 1.0s)  : Stop & Quit FingerTips completely
  - System Tray icon (right-click)        : Pause, Show/Hide Camera Preview, Quit
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import math
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import winreg
from pathlib import Path
from typing import Optional

import cv2
import mediapipe as mp
import pyautogui
from PIL import Image, ImageDraw
import pystray

from custom_gestures import execute_custom_action, finger_signature, load_custom_gestures
from overlay_hud import OverlayManager


# ==============================================================================
# CONFIGURATION — Tweak these values to customize sensitivity and feel
# ==============================================================================

# Camera settings
CAMERA_INDEX = 0
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
MIRROR_CAMERA = True

# Active control area (maps a comfortable center box of the camera to full screen)
ROI_MARGIN_X = 0.16   # 16% margin on left and right (center 68% active)
ROI_MARGIN_Y = 0.16   # 16% margin on top and bottom (center 68% active)

# Cursor smoothing & sensitivity (One-Euro adaptive filter: steady when still, snappy when moving)
SENSITIVITY = 0.88          # Multiplier for cursor speed (<1.0 = slower/more precise)
ONE_EURO_MIN_CUTOFF = 1.3   # Lower = smoother when still (1.0 .. 2.5)
ONE_EURO_BETA = 0.018       # Higher = less lag on fast hand sweeps (0.005 .. 0.05)
DEADZONE_PX = 2.5           # Ignore micro-jitter smaller than this many pixels

# Index + Thumb pinch thresholds (2D distance normalized to hand size + 3D z-depth check)
PINCH_THRESHOLD = 0.26          # Tight pad-to-pad touch (prevents perspective false clicks)
PINCH_RELEASE_THRESHOLD = 0.36  # Hysteresis: release above this to prevent flicker
PINCH_MIN_FRAMES = 2            # Require 2+ consecutive frames to eliminate 1-frame glitch clicks
PINCH_MAX_Z_DIFF = 0.09         # Max depth difference between thumb & finger to count as touching
DRAG_HOLD_TIME = 0.48           # Seconds held before pinch becomes click-and-drag
DOUBLE_TAP_WINDOW = 0.68        # Max seconds between two touches for Left click

# "Tata" wave to close tab / app
TATA_WAVE_WINDOW = 1.00         # Seconds to complete a wave
TATA_WAVE_MIN_MOVE = 0.055      # Minimum horizontal swing (normalized frame width) per reversal
TATA_WAVE_REVERSALS = 2         # Number of direction changes needed to trigger close
TATA_CLOSE_COOLDOWN = 1.50      # Cooldown after closing a tab/app

# Cooldowns & launchers (seconds)
CLICK_COOLDOWN = 0.15
OPEN_APP_COOLDOWN = 0.70        # Cooldown for Middle + Thumb double-click
PAUSE_HOLD_TIME = 0.42          # Hold closed fist briefly to toggle pause
PAUSE_TOGGLE_COOLDOWN = 1.00
QUIT_HOLD_TIME = 1.00           # Hold Thumb + Pinky (Shaka sign) for 1.0s to stop & quit app
LAUNCHER_HOLD_TIME = 0.35       # Hold gesture ~0.35s steadily to open app/site or trigger shortcut
LAUNCHER_GRACE_TIME = 0.18      # Ignore 1-2 frames of flicker while holding a shortcut
LAUNCHER_COOLDOWN = 2.50        # Prevent opening multiple tabs/windows from one gesture
YOUTUBE_URL = "https://www.youtube.com"
MOVIERULZ_URL = "https://www.google.com/search?q=movierulz"
WHATSAPP_WEB_URL = "https://web.whatsapp.com"
HAND_LOST_GRACE_TIME = 0.18     # Keep state briefly if 1-2 frames drop hand detection

# Scrolling (Windows wheel uses 120 units per notch)
SCROLL_SENSITIVITY = 2800.0     # Higher = faster scroll per hand movement
SCROLL_STEP_MIN = 24            # Minimum wheel units before sending a scroll event

# Preview window & HUD (camera hidden by default; toggle anytime from the System Tray icon)
SHOW_PREVIEW = False
SHOW_INDICATOR = True
BASIC_MODE_DEFAULT = False      # All gestures & shortcuts enabled by default (toggle Mouse-Only in Tray)
WINDOW_NAME = "FingerTips - Hand Gesture Control (Press Q to hide)"
PREVIEW_SCALE = 0.85            # Scale preview window size (e.g. 0.75 for smaller)

# Two-hand, rotation & directional control thresholds
TWO_HAND_LOCK_HOLD = 0.85       # Hold both fists together for 0.85s to Lock Screen
TWO_HAND_ZOOM_STEP = 0.060      # Palm distance change to trigger Ctrl++ / Ctrl+- zoom
HAND_ROTATION_DEG = 26.0        # Natural hand tilt (left/right) for Volume Down/Up
ROTATION_HOLD_TIME = 0.22       # Hold tilt briefly before volume step
ROTATION_COOLDOWN = 0.28
SWIPE_X_THRESHOLD = 0.180       # Wide flat horizontal 2-finger flick for Back / Forward
SWIPE_COOLDOWN = 0.95
COPY_PASTE_COOLDOWN = 0.70

# MediaPipe detection confidence (0.25 detects hands reliably in varied lighting & poses)
MIN_DETECTION_CONFIDENCE = 0.25
MIN_TRACKING_CONFIDENCE = 0.25

# ==============================================================================


# PyAutoGUI setup: remove default 100ms pause; corner safety is handled by map_to_screen()
pyautogui.PAUSE = 0
pyautogui.FAILSAFE = False


HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]

LANDMARKER_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)


class LandmarkPoint:
    """Normalized 3D landmark point matching MediaPipe's (x, y, z) interface."""

    __slots__ = ("x", "y", "z")

    def __init__(self, x: float, y: float, z: float = 0.0) -> None:
        self.x = x
        self.y = y
        self.z = z


class HandTracker:
    """
    Wrapper around MediaPipe Hands that supports both the classic `mp.solutions.hands`
    API and the newer `mediapipe.tasks.vision.HandLandmarker` API.
    """

    def __init__(self, min_detection: float, min_tracking: float) -> None:
        self._use_solutions = hasattr(mp, "solutions") and hasattr(mp.solutions, "hands")
        if self._use_solutions:
            self._hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                model_complexity=0,
                min_detection_confidence=min_detection,
                min_tracking_confidence=min_tracking,
            )
            self._landmarker = None
        else:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision as mp_vision

            model_path = self._ensure_model_file()
            base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
            # IMAGE mode runs full-frame palm detection every frame so tracking never gets stuck
            # on a stale/clipped ROI crop when the hand moves fast or changes pose.
            options = mp_vision.HandLandmarkerOptions(
                base_options=base_options,
                running_mode=mp_vision.RunningMode.IMAGE,
                num_hands=2,
                min_hand_detection_confidence=min_detection,
                min_hand_presence_confidence=min_tracking,
                min_tracking_confidence=min_tracking,
            )
            self._landmarker = mp_vision.HandLandmarker.create_from_options(options)
            self._hands = None

    @staticmethod
    def _ensure_model_file() -> Path:
        bundled = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "models" / "hand_landmarker.task"
        if bundled.exists():
            return bundled
        app_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        model_dir = app_dir / "models"
        model_dir.mkdir(parents=True, exist_ok=True)
        model_path = model_dir / "hand_landmarker.task"
        if not model_path.exists():
            print("Downloading MediaPipe hand_landmarker.task model (one-time setup)...")
            urllib.request.urlretrieve(LANDMARKER_MODEL_URL, model_path)
        return model_path

    def detect_all(self, rgb_frame) -> list[list[LandmarkPoint]]:
        """Return list of 21-landmark hands (up to 2 hands), largest/closest first."""
        if self._use_solutions:
            results = self._hands.process(rgb_frame)
            if not results.multi_hand_landmarks:
                return []
            hands = [
                [LandmarkPoint(p.x, p.y, p.z) for p in hand.landmark]
                for hand in results.multi_hand_landmarks
            ]
        else:
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
            results = self._landmarker.detect(mp_image)
            if not results.hand_landmarks:
                return []
            hands = [
                [LandmarkPoint(p.x, p.y, p.z) for p in hand]
                for hand in results.hand_landmarks
            ]

        if len(hands) > 1:
            hands.sort(key=lambda h: distance_2d(h[0], h[9]), reverse=True)
        return hands

    def detect(self, rgb_frame) -> Optional[list[LandmarkPoint]]:
        """Return 21 normalized landmarks for the primary hand, or None."""
        hands = self.detect_all(rgb_frame)
        return hands[0] if hands else None

    def close(self) -> None:
        if self._hands is not None:
            self._hands.close()
        if self._landmarker is not None:
            self._landmarker.close()


FRAME_ASPECT = FRAME_WIDTH / max(1, FRAME_HEIGHT)


def distance_2d(a: LandmarkPoint, b: LandmarkPoint) -> float:
    return math.hypot((a.x - b.x) * FRAME_ASPECT, a.y - b.y)


def distance_3d(a: LandmarkPoint, b: LandmarkPoint) -> float:
    return math.sqrt(((a.x - b.x) * FRAME_ASPECT) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def is_finger_extended(
    landmarks: list[LandmarkPoint],
    tip_idx: int,
    pip_idx: int,
    allow_forward: bool = False,
) -> bool:
    """
    Aspect-corrected finger extension detector.
    Supports normal upright/tilted poses and (when allow_forward=True) pointing directly toward the camera.
    """
    mcp_idx = pip_idx - 1
    wrist = landmarks[0]
    mcp = landmarks[mcp_idx]
    pip = landmarks[pip_idx]
    tip = landmarks[tip_idx]

    # Forward-pointing support (e.g. index finger pointing straight at screen/webcam)
    if allow_forward and tip.z < mcp.z - 0.035:
        d3_tip = distance_3d(wrist, tip)
        d3_pip = distance_3d(wrist, pip)
        v1x, v1y, v1z = (pip.x - mcp.x) * FRAME_ASPECT, pip.y - mcp.y, pip.z - mcp.z
        v2x, v2y, v2z = (tip.x - pip.x) * FRAME_ASPECT, tip.y - pip.y, tip.z - pip.z
        l1 = math.sqrt(v1x * v1x + v1y * v1y + v1z * v1z)
        l2 = math.sqrt(v2x * v2x + v2y * v2y + v2z * v2z)
        cos3 = (v1x * v2x + v1y * v2y + v1z * v2z) / (l1 * l2) if l1 > 1e-5 and l2 > 1e-5 else 0.0
        if d3_tip > d3_pip * 1.03 and cos3 > 0.30:
            return True

    d_wrist_tip = distance_2d(wrist, tip)
    d_wrist_pip = distance_2d(wrist, pip)
    d_wrist_mcp = distance_2d(wrist, mcp)

    # Folded check (lenient enough for shorter Pinky/Ring fingers while rejecting curled fingers)
    if d_wrist_tip <= d_wrist_pip * 1.02 or d_wrist_tip <= d_wrist_mcp * 1.12:
        return False

    v1x, v1y = (pip.x - mcp.x) * FRAME_ASPECT, pip.y - mcp.y
    v2x, v2y = (tip.x - pip.x) * FRAME_ASPECT, tip.y - pip.y
    len1 = math.hypot(v1x, v1y)
    len2 = math.hypot(v2x, v2y)

    if len1 > 1e-5 and len2 > 1e-5:
        cos_angle = (v1x * v2x + v1y * v2y) / (len1 * len2)
        if cos_angle < 0.18:
            return False

    return True


def is_thumb_extended(landmarks: list[LandmarkPoint], hand_scale: float) -> bool:
    """Return True when the thumb is extended outward/upward/downward away from the palm."""
    return (
        distance_2d(landmarks[4], landmarks[17]) > hand_scale * 0.90
        and distance_2d(landmarks[4], landmarks[5]) > hand_scale * 0.50
    )


def is_closed_fist(landmarks: list[LandmarkPoint], hand_scale: float) -> bool:
    """Return True when all four fingers are tightly folded into the palm and thumb is tucked."""
    fingers_curled = (
        not is_finger_extended(landmarks, 8, 6)
        and not is_finger_extended(landmarks, 12, 10)
        and not is_finger_extended(landmarks, 16, 14)
        and not is_finger_extended(landmarks, 20, 18)
    )
    index_folded = distance_2d(landmarks[0], landmarks[8]) < distance_2d(landmarks[0], landmarks[5]) * 1.15
    return fingers_curled and index_folded and not is_thumb_extended(landmarks, hand_scale)


def is_thumb_only_open(landmarks: list[LandmarkPoint], hand_scale: float) -> bool:
    """Return True when all four fingers are curled and the thumb is clearly extended."""
    fingers_curled = (
        not is_finger_extended(landmarks, 8, 6)
        and not is_finger_extended(landmarks, 12, 10)
        and not is_finger_extended(landmarks, 16, 14)
        and not is_finger_extended(landmarks, 20, 18)
    )
    return fingers_curled and is_thumb_extended(landmarks, hand_scale)


def is_reverse_thumb(landmarks: list[LandmarkPoint], hand_scale: float) -> bool:
    """Return True when thumb is pointing downward (thumbs down / reverse thumb)."""
    return landmarks[4].y > landmarks[2].y + hand_scale * 0.25


def get_hand_rotation_deg(landmarks: list[LandmarkPoint]) -> float:
    """Return hand tilt angle in degrees (-180..180); 0 = upright, negative = tilted left, positive = right."""
    dx = landmarks[9].x - landmarks[0].x
    dy = landmarks[0].y - landmarks[9].y
    return math.degrees(math.atan2(dx, max(1e-5, dy)))


def _run_async(fn, *args, **kwargs) -> None:
    """Run potentially slow OS/browser actions off the tracking thread so cursor never stalls."""
    threading.Thread(target=fn, args=args, kwargs=kwargs, daemon=True).start()


def send_volume_step(up: bool) -> None:
    """Adjust Windows master volume using native hardware media key events."""
    vk = 0xAF if up else 0xAE  # VK_VOLUME_UP / VK_VOLUME_DOWN
    try:
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP
    except Exception:
        try:
            pyautogui.press("volumeup" if up else "volumedown")
        except pyautogui.FailSafeException:
            pass


def lock_windows() -> None:
    """Lock the Windows workstation."""
    try:
        ctypes.windll.user32.LockWorkStation()
    except Exception:
        pass


def sleep_windows() -> None:
    """Put Windows to sleep."""
    try:
        ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
    except Exception:
        pass


def get_active_window_title() -> str:
    """Return the active Windows foreground window title (lowercase), or empty string."""
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.lower()
    except Exception:
        return ""


TABBED_APP_KEYWORDS = (
    "chrome",
    "edge",
    "firefox",
    "brave",
    "opera",
    "vivaldi",
    "visual studio code",
    "file explorer",
    "notepad++",
)


def get_active_window_class() -> str:
    """Return the active Windows foreground window class name, or empty string."""
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return ""
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
        return buf.value
    except Exception:
        return ""


DESKTOP_EXPLORER_CLASSES = ("Progman", "WorkerW", "CabinetWClass", "ExploreWClass")
DESKTOP_VIEW_CLASSES = DESKTOP_EXPLORER_CLASSES + ("SHELLDLL_DefView",)


def _get_window_class(hwnd) -> str:
    if not hwnd:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
        return buf.value
    except Exception:
        return ""


def is_desktop_or_explorer(x: Optional[int] = None, y: Optional[int] = None) -> bool:
    """Return True when the foreground window or the window under cursor is Desktop or Explorer."""
    if get_active_window_class() in DESKTOP_EXPLORER_CLASSES:
        return True
    if x is not None and y is not None:
        try:
            u32 = ctypes.windll.user32
            u32.WindowFromPoint.argtypes = [wintypes.POINT]
            u32.WindowFromPoint.restype = wintypes.HWND
            u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            u32.GetAncestor.restype = wintypes.HWND
            hwnd = u32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
            if hwnd:
                if _get_window_class(hwnd) in DESKTOP_VIEW_CLASSES:
                    return True
                root_hwnd = u32.GetAncestor(hwnd, 2)  # GA_ROOT
                if _get_window_class(root_hwnd) in DESKTOP_EXPLORER_CLASSES:
                    return True
        except Exception:
            pass
    return False


def _find_chrome_exe() -> Optional[str]:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def open_in_chrome(url: Optional[str] = None) -> None:
    """Open Google Chrome directly by executable path (falling back to start / webbrowser)."""
    chrome_exe = _find_chrome_exe()
    if chrome_exe:
        cmd = [chrome_exe]
        if url:
            cmd.append(url)
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass

    cmd = ["cmd", "/c", "start", "", "chrome"]
    if url:
        cmd.append(url)
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        if url:
            webbrowser.open(url)


def open_whatsapp() -> None:
    """Open WhatsApp Desktop if installed, otherwise open WhatsApp Web in Chrome."""
    has_desktop = False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"):
            has_desktop = True
    except OSError:
        has_desktop = False

    if has_desktop:
        try:
            subprocess.Popen(["cmd", "/c", "start", "whatsapp:"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
    open_in_chrome(WHATSAPP_WEB_URL)


def close_active_tab_or_app() -> str:
    """Send Ctrl+W for tabbed apps/browsers, or Alt+F4 to close standalone apps."""
    title = get_active_window_title()
    try:
        if any(kw in title for kw in TABBED_APP_KEYWORDS):
            pyautogui.hotkey("ctrl", "w")
            return "Tata -> Closed Tab"
        pyautogui.hotkey("alt", "f4")
        return "Tata -> Closed App"
    except pyautogui.FailSafeException:
        return "Tata"


def map_to_screen(norm_x: float, norm_y: float, screen_w: int, screen_h: int) -> tuple[float, float]:
    """Map normalized camera coordinates inside the center ROI to full screen coordinates."""
    x_min, x_max = ROI_MARGIN_X, 1.0 - ROI_MARGIN_X
    y_min, y_max = ROI_MARGIN_Y, 1.0 - ROI_MARGIN_Y

    rel_x = (norm_x - x_min) / max(1e-5, (x_max - x_min))
    rel_y = (norm_y - y_min) / max(1e-5, (y_max - y_min))

    # Apply sensitivity around the center (0.5, 0.5)
    rel_x = 0.5 + (rel_x - 0.5) * SENSITIVITY
    rel_y = 0.5 + (rel_y - 0.5) * SENSITIVITY

    # Keep 2px away from (0, 0) so PyAutoGUI failsafe never triggers at screen corners
    sx = clamp(rel_x, 0.0, 1.0) * (screen_w - 5) + 2
    sy = clamp(rel_y, 0.0, 1.0) * (screen_h - 5) + 2
    return sx, sy


def draw_overlay(
    frame,
    landmarks: Optional[list[LandmarkPoint]],
    gesture_label: str,
    paused: bool,
    fps: float,
) -> None:
    """Draw the active ROI box, hand landmarks, status badge, and current gesture name."""
    h, w, _ = frame.shape

    # Draw comfortable active control region
    rx1 = int(ROI_MARGIN_X * w)
    ry1 = int(ROI_MARGIN_Y * h)
    rx2 = int((1.0 - ROI_MARGIN_X) * w)
    ry2 = int((1.0 - ROI_MARGIN_Y) * h)
    roi_color = (0, 140, 255) if paused else (90, 220, 120)
    cv2.rectangle(frame, (rx1, ry1), (rx2, ry2), roi_color, 1)

    # Draw hand skeleton and key points
    if landmarks is not None:
        pts = [(int(p.x * w), int(p.y * h)) for p in landmarks]
        for start_idx, end_idx in HAND_CONNECTIONS:
            cv2.line(frame, pts[start_idx], pts[end_idx], (200, 200, 200), 2)
        for idx, pt in enumerate(pts):
            if idx in (4, 8, 12):
                cv2.circle(frame, pt, 6, (0, 220, 255), -1)
            else:
                cv2.circle(frame, pt, 3, (80, 255, 140), -1)

    # Top status bar
    cv2.rectangle(frame, (0, 0), (w, 44), (20, 20, 20), -1)
    status_text = f"PAUSED | {gesture_label}" if paused else f"ACTIVE | {gesture_label}"
    status_color = (0, 165, 255) if paused else (100, 255, 140)
    cv2.putText(frame, status_text, (12, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.68, status_color, 2)
    cv2.putText(frame, f"{fps:.0f} FPS", (w - 92, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 180, 180), 1)

    # Bottom finger-state HUD so user can see exactly which fingers are detected
    if landmarks is not None:
        hand_scale = max(1e-4, distance_2d(landmarks[0], landmarks[9]))
        fingers_hud = [
            ("T", is_thumb_extended(landmarks, hand_scale)),
            ("I", is_finger_extended(landmarks, 8, 6, allow_forward=True)),
            ("M", is_finger_extended(landmarks, 12, 10)),
            ("R", is_finger_extended(landmarks, 16, 14)),
            ("P", is_finger_extended(landmarks, 20, 18)),
        ]
        hud_text = "Fingers: " + " ".join(name for name, up in fingers_hud if up)
        if hud_text == "Fingers: ":
            hud_text = "Fingers: FIST"
        cv2.rectangle(frame, (0, h - 30), (w, h), (20, 20, 20), -1)
        cv2.putText(frame, hud_text, (12, h - 9), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 220), 1)


class OneEuroFilter:
    """Adaptive low-pass filter: steady at rest, zero lag on fast movement."""

    def __init__(self, min_cutoff: float = 1.3, beta: float = 0.018, d_cutoff: float = 1.0) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.x_prev: Optional[float] = None
        self.dx_prev: float = 0.0
        self.t_prev: Optional[float] = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(1e-5, cutoff))
        return 1.0 / (1.0 + tau / max(1e-5, dt))

    def filter(self, x: float, t: float) -> float:
        if self.t_prev is None or self.x_prev is None:
            self.t_prev = t
            self.x_prev = x
            self.dx_prev = 0.0
            return x
        dt = clamp(t - self.t_prev, 1e-4, 0.25)
        self.t_prev = t
        dx = (x - self.x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self.dx_prev
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * x + (1.0 - a) * self.x_prev
        self.x_prev = x_hat
        self.dx_prev = dx_hat
        return x_hat

    def reset(self, x: Optional[float] = None) -> None:
        self.x_prev = x
        self.dx_prev = 0.0
        self.t_prev = None


class GestureController:
    """Tracks gesture state transitions and translates them into Windows mouse actions."""

    def __init__(self, screen_w: int, screen_h: int) -> None:
        self.screen_w = screen_w
        self.screen_h = screen_h

        self.cursor_x, self.cursor_y = pyautogui.position()
        self.filter_x = OneEuroFilter(ONE_EURO_MIN_CUTOFF, ONE_EURO_BETA)
        self.filter_y = OneEuroFilter(ONE_EURO_MIN_CUTOFF, ONE_EURO_BETA)
        self.paused = False
        self.basic_mode = BASIC_MODE_DEFAULT
        self.last_palm_x: Optional[float] = None
        self.prev_palm_xy: Optional[tuple[float, float]] = None

        # Index + Thumb pinch state (single touch = right click, double touch = left click, hold = drag)
        self.pinching = False
        self.pinch_frames = 0
        self.pinch_start_time = 0.0
        self.dragging = False
        self.pending_tap_time: Optional[float] = None
        self.pending_tap_pos: Optional[tuple[float, float]] = None

        # Middle + Thumb, Copy (Ring), Paste (Pinky) with 2-frame debounce
        self.pinching_middle = False
        self.middle_pinch_frames = 0
        self.last_open_app_time = 0.0

        self.pinching_ring = False
        self.ring_pinch_frames = 0
        self.pinching_pinky = False
        self.pinky_pinch_frames = 0
        self.last_copy_paste = 0.0

        # Air Draw mode
        self.air_draw_mode = False
        self.on_draw_point = None
        self.on_draw_lift = None
        self.on_quit_app = None
        self.quit_start_time: Optional[float] = None
        self.quit_triggered = False

        # Hand rotation & 2-finger directional swipe
        self.rot_start_time: Optional[float] = None
        self.rot_dir: int = 0
        self.last_rot_action: float = 0.0
        self.prev_swipe_x: Optional[float] = None
        self.last_swipe_time: float = 0.0

        # Two-hand gestures (Lock Screen & Zoom)
        self.both_fists_start: Optional[float] = None
        self.both_fists_locked = False
        self.prev_two_hand_dist: Optional[float] = None

        # Custom gestures
        self.custom_gestures = load_custom_gestures()
        self.custom_hold_sig: Optional[str] = None
        self.custom_hold_start: float = 0.0
        self.custom_triggered = False

        # "Tata" wave state
        self.wave_anchor_x: Optional[float] = None
        self.wave_dir: int = 0
        self.wave_reversals: int = 0
        self.wave_start_time: float = 0.0
        self.last_tata_close: float = 0.0

        # Cooldowns
        self.last_click_time = 0.0
        self.last_pause_toggle = 0.0

        # Fist hold detection (edge-triggered so holding a fist toggles once)
        self.fist_start_time: Optional[float] = None
        self.fist_toggled = False

        # Edge-triggered launcher state (key -> start, triggered, last, seen)
        self.launcher_state: dict[str, dict] = {
            "youtube": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
            "movierulz": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
            "whatsapp": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
            "chrome": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
            "desktop": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
            "alttab": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
            "snip": {"start": None, "triggered": False, "last": -LAUNCHER_COOLDOWN, "seen": 0.0},
        }

        # Scroll reference & accumulator
        self.prev_scroll_y: Optional[float] = None
        self.scroll_accum: float = 0.0
        self.last_hand_seen: float = 0.0

    def release_drag_if_active(self) -> None:
        if self.dragging:
            try:
                pyautogui.mouseUp(button="left")
            except pyautogui.FailSafeException:
                pass
            self.dragging = False
        self.pinching = False
        self.pinch_frames = 0
        self.pinching_middle = False
        self.middle_pinch_frames = 0
        self.pinching_ring = False
        self.ring_pinch_frames = 0
        self.pinching_pinky = False
        self.pinky_pinch_frames = 0
        self.pending_tap_time = None
        self.pending_tap_pos = None
        self.prev_scroll_y = None
        self.prev_swipe_x = None
        self.prev_palm_xy = None
        self.scroll_accum = 0.0
        self._reset_wave()
        self.rot_start_time = None
        self.rot_dir = 0
        if self.on_draw_lift is not None:
            self.on_draw_lift()

    def reload_custom_gestures(self) -> None:
        self.custom_gestures = load_custom_gestures()

    def _reset_wave(self) -> None:
        self.wave_anchor_x = None
        self.wave_dir = 0
        self.wave_reversals = 0
        self.wave_start_time = 0.0

    def _reset_launchers(self, keep: Optional[str] = None, now: Optional[float] = None) -> None:
        for key, st in self.launcher_state.items():
            if key == keep:
                continue
            if now is not None and st["start"] is not None and (now - st["seen"]) <= LAUNCHER_GRACE_TIME:
                continue
            st["start"] = None
            st["triggered"] = False

    def _step_launcher(
        self,
        key: str,
        action,
        label: str,
        ready_label: str,
        now: float,
    ) -> str:
        self._reset_launchers(keep=key)
        self.prev_scroll_y = None
        self.scroll_accum = 0.0
        st = self.launcher_state[key]
        st["seen"] = now
        if st["start"] is None:
            st["start"] = now
        elif (
            not st["triggered"]
            and (now - st["start"]) >= LAUNCHER_HOLD_TIME
            and (now - st["last"]) >= LAUNCHER_COOLDOWN
        ):
            action()
            st["last"] = now
            st["triggered"] = True
            return label
        if st["triggered"]:
            return f"{label} (Done)"
        rem = max(0.0, LAUNCHER_HOLD_TIME - (now - st["start"]))
        return f"{ready_label} ({rem:.1f}s)"

    def _move_cursor_smooth(self, norm_x: float, norm_y: float, now: float) -> None:
        target_x, target_y = map_to_screen(norm_x, norm_y, self.screen_w, self.screen_h)
        fx = self.filter_x.filter(target_x, now)
        fy = self.filter_y.filter(target_y, now)
        if math.hypot(fx - self.cursor_x, fy - self.cursor_y) < DEADZONE_PX:
            return

        self.cursor_x, self.cursor_y = fx, fy
        try:
            ctypes.windll.user32.SetCursorPos(int(self.cursor_x), int(self.cursor_y))
        except Exception:
            try:
                pyautogui.moveTo(int(self.cursor_x), int(self.cursor_y))
            except pyautogui.FailSafeException:
                pass

    def update_hands(self, hands: list[list[LandmarkPoint]], now: float) -> str:
        """Process 0, 1, or 2 detected hands."""
        if not hands:
            self.both_fists_start = None
            self.both_fists_locked = False
            self.prev_two_hand_dist = None
            return self.update(None, now)

        if len(hands) >= 2 and not self.paused:
            h1, h2 = hands[0], hands[1]
            s1 = max(1e-4, distance_2d(h1[0], h1[9]))
            s2 = max(1e-4, distance_2d(h2[0], h2[9]))
            valid_two_hands = s1 >= 0.08 and s2 >= 0.08 and min(s1, s2) >= 0.55 * max(s1, s2)

            if valid_two_hands:
                # Two-hand Both Fists (hold 0.85s) -> Lock Screen
                if is_closed_fist(h1, s1) and is_closed_fist(h2, s2):
                    self.release_drag_if_active()
                    self.prev_two_hand_dist = None
                    if self.both_fists_start is None:
                        self.both_fists_start = now
                    elif not self.both_fists_locked and (now - self.both_fists_start) >= TWO_HAND_LOCK_HOLD:
                        self.both_fists_locked = True
                        lock_windows()
                        return "2-Hand Lock Screen"
                    return "Both Fists (Hold to Lock)"

                self.both_fists_start = None
                self.both_fists_locked = False

                # Two-hand Open Palms -> Zoom In / Zoom Out
                h1_open = all(is_finger_extended(h1, t, p) for t, p in ((8, 6), (12, 10), (16, 14), (20, 18)))
                h2_open = all(is_finger_extended(h2, t, p) for t, p in ((8, 6), (12, 10), (16, 14), (20, 18)))
                if h1_open and h2_open:
                    dist = distance_2d(h1[9], h2[9])
                    if self.prev_two_hand_dist is not None:
                        delta = dist - self.prev_two_hand_dist
                        if delta > TWO_HAND_ZOOM_STEP:
                            self.prev_two_hand_dist = dist
                            try:
                                pyautogui.hotkey("ctrl", "=")
                            except pyautogui.FailSafeException:
                                pass
                            return "2-Hand Zoom In"
                        if delta < -TWO_HAND_ZOOM_STEP:
                            self.prev_two_hand_dist = dist
                            try:
                                pyautogui.hotkey("ctrl", "-")
                            except pyautogui.FailSafeException:
                                pass
                            return "2-Hand Zoom Out"
                    else:
                        self.prev_two_hand_dist = dist
                    return "2-Hand Zoom Ready"
            self.prev_two_hand_dist = None
        else:
            self.both_fists_start = None
            self.both_fists_locked = False
            self.prev_two_hand_dist = None

        return self.update(hands[0], now)

    def update(self, landmarks: Optional[list[LandmarkPoint]], now: float) -> str:
        if landmarks is None:
            if (now - self.last_hand_seen) > HAND_LOST_GRACE_TIME:
                self.release_drag_if_active()
                self.fist_start_time = None
                self.fist_toggled = False
                return "No hand detected"
            return "Tracking..."

        self.last_hand_seen = now

        # Hand scale: wrist (0) to middle finger MCP (9)
        hand_scale = max(1e-4, distance_2d(landmarks[0], landmarks[9]))

        # 1. Closed fist -> Pause / Resume toggle
        if is_closed_fist(landmarks, hand_scale):
            self.release_drag_if_active()
            if self.fist_start_time is None:
                self.fist_start_time = now
            elif (
                not self.fist_toggled
                and (now - self.fist_start_time) >= PAUSE_HOLD_TIME
                and (now - self.last_pause_toggle) >= PAUSE_TOGGLE_COOLDOWN
            ):
                self.paused = not self.paused
                self.last_pause_toggle = now
                self.fist_toggled = True
            return "Paused (Fist)" if self.paused else "Fist (Hold to pause)"

        self.fist_start_time = None
        self.fist_toggled = False

        thumb_tip = landmarks[4]
        index_tip = landmarks[8]
        middle_tip = landmarks[12]
        ring_tip = landmarks[16]
        pinky_tip = landmarks[20]

        index_up = is_finger_extended(landmarks, 8, 6, allow_forward=True)
        middle_up = is_finger_extended(landmarks, 12, 10)
        ring_up = is_finger_extended(landmarks, 16, 14)
        pinky_up = is_finger_extended(landmarks, 20, 18)

        # 1b. Thumb + Pinky out (Shaka sign, hold 1.0s) -> Stop & Quit FingerTips (works even when paused)
        if is_thumb_extended(landmarks, hand_scale) and pinky_up and not index_up and not middle_up and not ring_up:
            self.release_drag_if_active()
            if self.quit_start_time is None:
                self.quit_start_time = now
            elif not self.quit_triggered and (now - self.quit_start_time) >= QUIT_HOLD_TIME:
                self.quit_triggered = True
                if self.on_quit_app is not None:
                    self.on_quit_app()
                return "Stopping FingerTips..."
            rem = max(0.0, QUIT_HOLD_TIME - (now - self.quit_start_time))
            return f"Hold to Stop ({rem:.1f}s)"
        self.quit_start_time = None
        self.quit_triggered = False

        if self.paused:
            return "Paused (Open fist to resume)"

        # Air Draw mode: Index finger draws on screen overlay; pinch lifts pen
        if self.air_draw_mode:
            pinch_ratio = distance_2d(thumb_tip, index_tip) / hand_scale
            if pinch_ratio < PINCH_THRESHOLD:
                if self.on_draw_lift is not None:
                    self.on_draw_lift()
                return "Air Draw (Pen Up)"
            if index_up and not middle_up and not ring_up and not pinky_up:
                sx, sy = map_to_screen(index_tip.x, index_tip.y, self.screen_w, self.screen_h)
                if self.on_draw_point is not None:
                    self.on_draw_point(int(sx), int(sy))
                return "Air Drawing"
            if self.on_draw_lift is not None:
                self.on_draw_lift()
            return "Air Draw (Idle)"

        pinch_ratio = distance_2d(thumb_tip, index_tip) / hand_scale
        middle_pinch_ratio = distance_2d(thumb_tip, middle_tip) / hand_scale
        ring_pinch_ratio = distance_2d(thumb_tip, ring_tip) / hand_scale
        pinky_pinch_ratio = distance_2d(thumb_tip, pinky_tip) / hand_scale

        index_z_ok = abs(thumb_tip.z - index_tip.z) <= PINCH_MAX_Z_DIFF
        middle_z_ok = abs(thumb_tip.z - middle_tip.z) <= PINCH_MAX_Z_DIFF
        ring_z_ok = abs(thumb_tip.z - ring_tip.z) <= PINCH_MAX_Z_DIFF
        pinky_z_ok = abs(thumb_tip.z - pinky_tip.z) <= PINCH_MAX_Z_DIFF

        # 2. Index + Thumb -> Single touch (Right Click), Double touch (Left Click / Open), Hold (Drag)
        # Allow naturally bent index reaching to pinch, with 3D Z check + 2-frame debounce.
        index_out = index_up or (distance_2d(landmarks[0], index_tip) > distance_2d(landmarks[0], landmarks[5]) * 1.15)
        if not self.pinching:
            if index_out and index_z_ok and pinch_ratio < PINCH_THRESHOLD and pinch_ratio <= middle_pinch_ratio:
                self.pinch_frames += 1
                if self.pinch_frames >= PINCH_MIN_FRAMES:
                    self.pinching = True
                    self.pinch_frames = 0
                    self.pinch_start_time = now
                    self.prev_scroll_y = None
                    self._reset_wave()
                    return "Touch..."
            else:
                self.pinch_frames = 0
        else:
            held = now - self.pinch_start_time
            if pinch_ratio > PINCH_RELEASE_THRESHOLD or not index_z_ok:
                self.pinching = False
                if self.dragging:
                    try:
                        pyautogui.mouseUp(button="left")
                    except Exception:
                        pass
                    self.dragging = False
                    self.pending_tap_time = None
                    return "Drop"

                # Quick release: 2nd touch -> Left Click (or Double-Click on Desktop/Explorer to open apps/folders)
                if self.pending_tap_time is not None and (now - self.pending_tap_time) <= DOUBLE_TAP_WINDOW:
                    self.pending_tap_time = None
                    self.pending_tap_pos = None
                    if (now - self.last_click_time) >= CLICK_COOLDOWN:
                        try:
                            if is_desktop_or_explorer(int(self.cursor_x), int(self.cursor_y)):
                                pyautogui.doubleClick(button="left", interval=0.04)
                                self.last_click_time = now
                                return "Open App / Folder (Double Touch)"
                            pyautogui.click(button="left")
                        except Exception:
                            pass
                        self.last_click_time = now
                    return "Left Click (Double Touch)"

                self.pending_tap_time = now
                self.pending_tap_pos = (index_tip.x, index_tip.y)
                return "Single Touch..."
            else:
                if not self.dragging and held >= DRAG_HOLD_TIME:
                    try:
                        pyautogui.mouseDown(button="left")
                    except Exception:
                        pass
                    self.dragging = True
                    self.pending_tap_time = None

                if self.dragging:
                    index_pip = landmarks[6]
                    aim_x = 0.65 * index_tip.x + 0.35 * index_pip.x
                    aim_y = 0.65 * index_tip.y + 0.35 * index_pip.y
                    self._move_cursor_smooth(aim_x, aim_y, now)
                    return "Dragging"
                return "Hold to Drag..."

        # 3. Middle + Thumb touch -> Double-click (2-frame debounce + 3D Z check)
        middle_out = middle_up or (
            distance_2d(landmarks[0], middle_tip) > distance_2d(landmarks[0], landmarks[9]) * 1.15
        )
        if not self.pinching_middle:
            if (
                not self.basic_mode
                and index_out
                and middle_out
                and not ring_up
                and not pinky_up
                and middle_z_ok
                and middle_pinch_ratio < PINCH_THRESHOLD
                and middle_pinch_ratio < pinch_ratio
            ):
                self.middle_pinch_frames += 1
                if self.middle_pinch_frames >= PINCH_MIN_FRAMES:
                    self.pinching_middle = True
                    self.middle_pinch_frames = 0
                    self.pending_tap_time = None
                    self.prev_scroll_y = None
                    self._reset_wave()
                    if (now - self.last_open_app_time) >= OPEN_APP_COOLDOWN:
                        _run_async(pyautogui.doubleClick, button="left", interval=0.04)
                        self.last_open_app_time = now
                    return "Open App (Double Click)"
            else:
                self.middle_pinch_frames = 0
        else:
            if middle_pinch_ratio > PINCH_RELEASE_THRESHOLD or not middle_z_ok:
                self.pinching_middle = False
            else:
                return "Open App (Double Click)"

        # 3b. Thumb + Ring touch -> Copy (Ctrl+C) (2-frame debounce + 3D Z check)
        if not self.pinching_ring:
            if (
                not self.basic_mode
                and index_up
                and middle_up
                and ring_up
                and not pinky_up
                and ring_z_ok
                and ring_pinch_ratio < PINCH_THRESHOLD
                and ring_pinch_ratio < pinch_ratio
                and ring_pinch_ratio < middle_pinch_ratio
            ):
                self.ring_pinch_frames += 1
                if self.ring_pinch_frames >= PINCH_MIN_FRAMES:
                    self.pinching_ring = True
                    self.ring_pinch_frames = 0
                    self.pending_tap_time = None
                    if (now - self.last_copy_paste) >= COPY_PASTE_COOLDOWN:
                        _run_async(pyautogui.hotkey, "ctrl", "c")
                        self.last_copy_paste = now
                    return "Copy (Ctrl+C)"
            else:
                self.ring_pinch_frames = 0
        else:
            if ring_pinch_ratio > PINCH_RELEASE_THRESHOLD or not ring_z_ok:
                self.pinching_ring = False
            else:
                return "Copy (Ctrl+C)"

        # 3c. Thumb + Pinky touch -> Paste (Ctrl+V) (2-frame debounce + 3D Z check)
        if not self.pinching_pinky:
            if (
                not self.basic_mode
                and index_up
                and middle_up
                and pinky_up
                and pinky_z_ok
                and pinky_pinch_ratio < PINCH_THRESHOLD
                and pinky_pinch_ratio < pinch_ratio
                and pinky_pinch_ratio < middle_pinch_ratio
                and pinky_pinch_ratio < ring_pinch_ratio
            ):
                self.pinky_pinch_frames += 1
                if self.pinky_pinch_frames >= PINCH_MIN_FRAMES:
                    self.pinching_pinky = True
                    self.pinky_pinch_frames = 0
                    self.pending_tap_time = None
                    if (now - self.last_copy_paste) >= COPY_PASTE_COOLDOWN:
                        _run_async(pyautogui.hotkey, "ctrl", "v")
                        self.last_copy_paste = now
                    return "Paste (Ctrl+V)"
            else:
                self.pinky_pinch_frames = 0
        else:
            if pinky_pinch_ratio > PINCH_RELEASE_THRESHOLD or not pinky_z_ok:
                self.pinching_pinky = False
            else:
                return "Paste (Ctrl+V)"

        # Fire delayed single-touch Right Click once double-tap window expires.
        # Do NOT freeze the cursor for the whole 0.55s window: resume cursor movement as soon
        # as the user starts moving away from the tap spot!
        if self.pending_tap_time is not None:
            if (now - self.pending_tap_time) > DOUBLE_TAP_WINDOW:
                self.pending_tap_time = None
                self.pending_tap_pos = None
                if (now - self.last_click_time) >= CLICK_COOLDOWN:
                    try:
                        pyautogui.click(button="right")
                    except Exception:
                        pass
                    self.last_click_time = now
                return "Right Click (Single Touch)"
            if (
                self.pending_tap_pos is not None
                and distance_2d(index_tip, LandmarkPoint(*self.pending_tap_pos)) <= hand_scale * 0.18
            ):
                return "Waiting 2nd touch..."

        # 4. "Tata" wave & Hand Rotation (all 4 fingers up)
        if index_up and middle_up and ring_up and pinky_up:
            palm_x = landmarks[9].x
            palm_moving = self.last_palm_x is not None and abs(palm_x - self.last_palm_x) > 0.015
            self.last_palm_x = palm_x

            if self.wave_anchor_x is None or (now - self.wave_start_time) > TATA_WAVE_WINDOW:
                self.wave_anchor_x = palm_x
                self.wave_dir = 0
                self.wave_reversals = 0
                self.wave_start_time = now
            else:
                dx = palm_x - self.wave_anchor_x
                if abs(dx) >= TATA_WAVE_MIN_MOVE:
                    new_dir = 1 if dx > 0 else -1
                    if self.wave_dir != 0 and new_dir != self.wave_dir:
                        self.wave_reversals += 1
                    self.wave_dir = new_dir
                    self.wave_anchor_x = palm_x

                    if (
                        self.wave_reversals >= TATA_WAVE_REVERSALS
                        and (now - self.last_tata_close) >= TATA_CLOSE_COOLDOWN
                    ):
                        self.last_tata_close = now
                        self._reset_wave()
                        self.rot_start_time = None
                        self.rot_dir = 0
                        return close_active_tab_or_app()

            # Hand Rotation -> Volume Down / Up (only when not waving Tata)
            if not self.basic_mode and self.wave_reversals == 0:
                angle = get_hand_rotation_deg(landmarks)
                if abs(angle) >= HAND_ROTATION_DEG:
                    rdir = 1 if angle > 0 else -1
                    if self.rot_dir != rdir or self.rot_start_time is None:
                        self.rot_dir = rdir
                        self.rot_start_time = now
                    elif (now - self.rot_start_time) >= ROTATION_HOLD_TIME and (now - self.last_rot_action) >= ROTATION_COOLDOWN:
                        self.last_rot_action = now
                        send_volume_step(rdir > 0)
                        return "Volume Up (Tilt Right)" if rdir > 0 else "Volume Down (Tilt Left)"
                    return "Tilting..."
            self.rot_start_time = None
            self.rot_dir = 0
        else:
            self._reset_wave()
            self.rot_start_time = None
            self.rot_dir = 0
            self.last_palm_x = None

        # Track palm velocity so fast hand sweeps never accidentally fire launchers/shortcuts
        cur_palm_xy = (landmarks[9].x, landmarks[9].y)
        palm_steady = True
        if self.prev_palm_xy is not None:
            palm_delta = math.hypot(cur_palm_xy[0] - self.prev_palm_xy[0], cur_palm_xy[1] - self.prev_palm_xy[1])
            palm_steady = palm_delta < 0.045
        self.prev_palm_xy = cur_palm_xy

        # 5. Finger-only launchers & Windows shortcuts (grace period prevents 1-frame flicker resets)
        if not self.basic_mode and palm_steady:
            if pinky_up and not index_up and not middle_up and not ring_up:
                return self._step_launcher("youtube", lambda: _run_async(open_in_chrome, YOUTUBE_URL), "Opening YouTube in Chrome", "YouTube", now)

            if is_thumb_only_open(landmarks, hand_scale):
                if is_reverse_thumb(landmarks, hand_scale):
                    return self._step_launcher("whatsapp", lambda: _run_async(open_whatsapp), "Opening WhatsApp", "WhatsApp", now)
                return self._step_launcher("movierulz", lambda: _run_async(open_in_chrome, MOVIERULZ_URL), "Opening Movierulz in Chrome", "Movierulz", now)

            if middle_up and not index_up and not ring_up and not pinky_up:
                return self._step_launcher("chrome", lambda: _run_async(open_in_chrome, None), "Opening Chrome", "Chrome", now)

            if index_up and middle_up and ring_up and not pinky_up:
                return self._step_launcher(
                    "desktop",
                    lambda: _run_async(pyautogui.hotkey, "win", "d"),
                    "Show Desktop (Win+D)",
                    "Desktop",
                    now,
                )

            if index_up and pinky_up and not middle_up and not ring_up:
                return self._step_launcher(
                    "alttab",
                    lambda: _run_async(pyautogui.hotkey, "alt", "tab"),
                    "Switch Window (Alt+Tab)",
                    "Alt+Tab",
                    now,
                )

            if middle_up and ring_up and pinky_up and not index_up:
                return self._step_launcher(
                    "snip",
                    lambda: _run_async(pyautogui.hotkey, "win", "shift", "s"),
                    "Screenshot (Win+Shift+S)",
                    "Screenshot",
                    now,
                )

        self._reset_launchers(now=now)

        # 6. Two fingers up (Index + Middle, Ring & Pinky down) -> Scroll up / down (or flat wide flick Back/Forward)
        if index_up and middle_up and not ring_up and not pinky_up:
            mid_x = (index_tip.x + middle_tip.x) * 0.5
            mid_y = (index_tip.y + middle_tip.y) * 0.5
            if self.prev_swipe_x is not None and self.prev_scroll_y is not None:
                dx = mid_x - self.prev_swipe_x
                dy = mid_y - self.prev_scroll_y
                if (
                    not self.basic_mode
                    and abs(dx) >= SWIPE_X_THRESHOLD
                    and abs(dy) < 0.015
                    and (now - self.last_swipe_time) >= SWIPE_COOLDOWN
                ):
                    self.last_swipe_time = now
                    self.prev_swipe_x = mid_x
                    self.prev_scroll_y = mid_y
                    if dx < 0:
                        _run_async(pyautogui.hotkey, "alt", "left")
                        return "Swipe Left (Back)"
                    _run_async(pyautogui.hotkey, "alt", "right")
                    return "Swipe Right (Forward)"
                self.scroll_accum += -dy * SCROLL_SENSITIVITY
                if abs(self.scroll_accum) >= SCROLL_STEP_MIN:
                    scroll_amount = int(self.scroll_accum)
                    self.scroll_accum -= scroll_amount
                    try:
                        pyautogui.scroll(scroll_amount)
                    except Exception:
                        pass
            self.prev_swipe_x = mid_x
            self.prev_scroll_y = mid_y
            return "Scroll"

        self.prev_swipe_x = None
        self.prev_scroll_y = None
        self.scroll_accum = 0.0

        # 7. Pointing (Index up, Middle & Pinky down) -> Move cursor smoothly.
        # Keep cursor moving even if Ring drifts up while pointing; only run I+R custom gesture
        # when user intentionally freezes in place after moving.
        if index_up and not middle_up and not pinky_up:
            self.custom_hold_sig = None
            self.custom_triggered = False
            index_pip = landmarks[6]
            aim_x = 0.65 * index_tip.x + 0.35 * index_pip.x
            aim_y = 0.65 * index_tip.y + 0.35 * index_pip.y
            self._move_cursor_smooth(aim_x, aim_y, now)
            return "Move Cursor"

        # 8. Custom Gestures from custom_gestures.json (require steady hand)
        if not self.basic_mode and palm_steady:
            thumb_ext = is_thumb_extended(landmarks, hand_scale)
            sig = finger_signature(thumb_ext, index_up, middle_up, ring_up, pinky_up)
            if sig and sig in self.custom_gestures:
                if self.custom_hold_sig != sig:
                    self.custom_hold_sig = sig
                    self.custom_hold_start = now
                    self.custom_triggered = False
                elif not self.custom_triggered and (now - self.custom_hold_start) >= LAUNCHER_HOLD_TIME:
                    self.custom_triggered = True
                    return execute_custom_action(self.custom_gestures[sig], lambda u=None: _run_async(open_in_chrome, u))
                return f"Custom ({sig})..."

        self.custom_hold_sig = None
        self.custom_triggered = False
        return "Idle"


def _load_tray_icon() -> Image.Image:
    """Load fingertips.ico if available, otherwise generate a clean fallback icon."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    ico_path = base / "fingertips.ico"
    if ico_path.exists():
        try:
            return Image.open(ico_path).convert("RGBA")
        except Exception:
            pass
    img = Image.new("RGBA", (64, 64), (18, 24, 38, 255))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([18, 12, 46, 52], radius=12, fill=(0, 220, 180, 255))
    return img


def _show_message(title: str, text: str, error: bool = False) -> None:
    """Display a native Windows dialog box (essential in --windowed EXE mode)."""
    try:
        flags = 0x10 if error else 0x40
        ctypes.windll.user32.MessageBoxW(0, text, title, flags)
    except Exception:
        print(f"{title}: {text}")


def _log_error(exc: BaseException) -> None:
    try:
        import traceback
        app_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        (app_dir / "fingertips_error.log").write_text(traceback.format_exc(), encoding="utf-8")
    except Exception:
        pass


def _acquire_single_instance_mutex():
    """Return mutex handle if this is the first running instance, else None."""
    try:
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, "FingerTipsGestureAppMutex")
        if ctypes.windll.kernel32.GetLastError() == 183:
            return None
        return handle
    except Exception:
        return True


def main() -> None:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        _show_message(
            "FingerTips Already Running",
            "FingerTips is already running in the background!\n\n"
            "Check the top-center gesture bar or right-click the FingerTips icon "
            "in your System Tray (bottom-right near the clock).",
        )
        return

    screen_w, screen_h = pyautogui.size()
    controller = GestureController(screen_w, screen_h)

    stop_event = threading.Event()
    state = {
        "show_preview": SHOW_PREVIEW,
        "preview_open": False,
        "show_indicator": SHOW_INDICATOR,
        "show_vbuttons": False,
        "show_keyboard": False,
    }

    overlay_ref: dict[str, Optional[OverlayManager]] = {"mgr": None}

    def toggle_pause() -> None:
        controller.paused = not controller.paused
        if controller.paused:
            controller.release_drag_if_active()

    def toggle_vbuttons() -> None:
        state["show_vbuttons"] = not state["show_vbuttons"]
        if overlay_ref["mgr"] is not None:
            overlay_ref["mgr"].post("vbuttons", state["show_vbuttons"])

    def toggle_keyboard() -> None:
        state["show_keyboard"] = not state["show_keyboard"]
        if overlay_ref["mgr"] is not None:
            overlay_ref["mgr"].post("keyboard", state["show_keyboard"])

    def toggle_draw() -> None:
        controller.air_draw_mode = not controller.air_draw_mode
        if overlay_ref["mgr"] is not None:
            overlay_ref["mgr"].post("draw_visible", controller.air_draw_mode)

    def clear_draw() -> None:
        if overlay_ref["mgr"] is not None:
            overlay_ref["mgr"].post("draw_clear")

    def toggle_indicator() -> None:
        state["show_indicator"] = not state["show_indicator"]

    def toggle_preview() -> None:
        state["show_preview"] = not state["show_preview"]

    def do_copy() -> None:
        pyautogui.hotkey("ctrl", "c")

    def do_paste() -> None:
        pyautogui.hotkey("ctrl", "v")

    def do_vol_down() -> None:
        send_volume_step(False)

    def do_vol_up() -> None:
        send_volume_step(True)

    def toggle_basic_mode() -> None:
        controller.basic_mode = not controller.basic_mode

    def do_quit() -> None:
        stop_event.set()
        if overlay_ref["mgr"] is not None:
            overlay_ref["mgr"].post("quit")
        try:
            tray_icon.stop()
        except Exception:
            pass

    overlay = OverlayManager(
        callbacks={
            "copy": do_copy,
            "paste": do_paste,
            "vol_down": do_vol_down,
            "vol_up": do_vol_up,
            "toggle_keyboard": toggle_keyboard,
            "toggle_draw": toggle_draw,
            "clear_draw": clear_draw,
            "toggle_pause": toggle_pause,
            "lock": lock_windows,
            "sleep": sleep_windows,
            "quit": do_quit,
        }
    )
    overlay_ref["mgr"] = overlay
    overlay.post("status", "AIR MOUSE | Starting camera...", False, state["show_indicator"])
    controller.on_draw_point = lambda x, y: overlay.post("draw_pt", x, y)
    controller.on_draw_lift = lambda: overlay.post("draw_lift")
    controller.on_quit_app = do_quit

    def on_quit(icon, item) -> None:
        do_quit()

    tray_icon = pystray.Icon(
        "FingerTips",
        _load_tray_icon(),
        "FingerTips - Hand Gesture Control",
        menu=pystray.Menu(
            pystray.MenuItem("Pause Tracking", lambda i, it: toggle_pause(), checked=lambda it: controller.paused),
            pystray.MenuItem("Advanced Gestures (All Shortcuts)", lambda i, it: toggle_basic_mode(), checked=lambda it: not controller.basic_mode),
            pystray.MenuItem("Air Keyboard", lambda i, it: toggle_keyboard(), checked=lambda it: state["show_keyboard"]),
            pystray.MenuItem("Virtual Buttons", lambda i, it: toggle_vbuttons(), checked=lambda it: state["show_vbuttons"]),
            pystray.MenuItem("Air Drawing", lambda i, it: toggle_draw(), checked=lambda it: controller.air_draw_mode),
            pystray.MenuItem("Clear Drawing", lambda i, it: clear_draw()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Show Gesture Indicator", lambda i, it: toggle_indicator(), checked=lambda it: state["show_indicator"]),
            pystray.MenuItem("Show Camera Preview", lambda i, it: toggle_preview(), checked=lambda it: state["show_preview"]),
            pystray.MenuItem("Reload Custom Gestures", lambda i, it: controller.reload_custom_gestures()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Lock Screen", lambda i, it: lock_windows()),
            pystray.MenuItem("Sleep PC", lambda i, it: sleep_windows()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", on_quit),
        ),
    )

    def run_tray() -> None:
        try:
            tray_icon.run()
        except Exception as exc:
            _log_error(exc)

    threading.Thread(target=run_tray, daemon=True).start()

    def tracking_loop() -> None:
        cap = None
        tracker = None
        grabber_lock = threading.Lock()
        latest = {"frame": None, "id": 0}

        try:
            cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(CAMERA_INDEX)
            if not cap.isOpened():
                raise RuntimeError(
                    f"Could not open webcam (index {CAMERA_INDEX}).\n"
                    "Check that your camera is connected and not in use by another app."
                )

            cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
            cap.set(cv2.CAP_PROP_FPS, 30)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            def frame_grabber() -> None:
                while not stop_event.is_set():
                    ok, raw = cap.read()
                    if ok and raw is not None:
                        with grabber_lock:
                            latest["frame"] = raw
                            latest["id"] += 1
                    else:
                        time.sleep(0.005)

            grabber_thread = threading.Thread(target=frame_grabber, daemon=True)
            grabber_thread.start()

            tracker = HandTracker(MIN_DETECTION_CONFIDENCE, MIN_TRACKING_CONFIDENCE)

            prev_time = time.monotonic()
            fps = 0.0
            last_hud_push = 0.0
            last_frame_id = 0

            while not stop_event.is_set():
                with grabber_lock:
                    fid = latest["id"]
                    frame = latest["frame"]

                if frame is None or fid == last_frame_id:
                    time.sleep(0.002)
                    continue
                last_frame_id = fid

                if MIRROR_CAMERA:
                    frame = cv2.flip(frame, 1)
                else:
                    frame = frame.copy()

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                if rgb[::8, ::8].mean() < 85:
                    rgb = cv2.convertScaleAbs(rgb, alpha=1.25, beta=18)
                hands = tracker.detect_all(rgb)

                now = time.monotonic()
                dt = max(1e-5, now - prev_time)
                fps = 0.9 * fps + 0.1 * (1.0 / dt) if fps > 0 else (1.0 / dt)
                prev_time = now

                gesture_label = controller.update_hands(hands, now)

                if (now - last_hud_push) >= 0.06:
                    mode = "PAUSED" if controller.paused else ("AIR DRAW" if controller.air_draw_mode else "AIR MOUSE")
                    overlay.post("status", f"{mode} | {gesture_label}", controller.paused, state["show_indicator"])
                    last_hud_push = now

                if state["show_preview"]:
                    primary = hands[0] if hands else None
                    draw_overlay(frame, primary, gesture_label, controller.paused, fps)
                    if PREVIEW_SCALE != 1.0:
                        disp_w = int(frame.shape[1] * PREVIEW_SCALE)
                        disp_h = int(frame.shape[0] * PREVIEW_SCALE)
                        display_frame = cv2.resize(frame, (disp_w, disp_h))
                    else:
                        display_frame = frame

                    cv2.imshow(WINDOW_NAME, display_frame)
                    state["preview_open"] = True
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), ord("Q")):
                        state["show_preview"] = False
                elif state["preview_open"]:
                    cv2.destroyAllWindows()
                    state["preview_open"] = False
        except Exception as exc:
            _log_error(exc)
            stop_event.set()
            overlay.post("quit")
            _show_message("FingerTips Error", f"FingerTips could not start:\n\n{exc}", error=True)
        finally:
            stop_event.set()
            controller.release_drag_if_active()
            try:
                grabber_thread.join(timeout=0.5)
            except Exception:
                pass
            if tracker is not None:
                tracker.close()
            if cap is not None:
                cap.release()
            cv2.destroyAllWindows()

    threading.Thread(target=tracking_loop, daemon=True).start()
    print("FingerTips running in background (System Tray). Camera is hidden; use the tray icon for controls.")

    try:
        overlay.run()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        try:
            tray_icon.stop()
        except Exception:
            pass


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        _log_error(exc)
        _show_message("FingerTips Startup Error", f"Failed to start FingerTips:\n\n{exc}", error=True)
