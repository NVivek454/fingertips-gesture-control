# FingerTips — Windows Hand-Gesture Desktop Control

## 1. Project Overview

**FingerTips** is a real-time Windows desktop automation and accessibility application that converts hand gestures captured by a standard built-in webcam into smooth mouse movement, clicks, drag-and-drop, scrolling, keyboard input, on-screen drawing, and Windows system shortcuts. It runs silently from the Windows System Tray with a non-focus-stealing top-center status pill and an optional live landmark preview window.

---

## 2. Features

- **Air Mouse (One-Euro Adaptive Filter)**: Filters camera micro-jitter when your hand is steady while preserving fast responsiveness during wide screen sweeps, driving the cursor directly via Windows `SetCursorPos`.
- **Pinch Clicks & Drag-and-Drop**:
  - Single Index + Thumb touch triggers **Right Click**.
  - Double Index + Thumb touch triggers **Left Click** in apps/browsers and automatically sends **Double-Click** on the Windows Desktop or File Explorer to open icons and folders.
  - Pinch-and-hold engages **Click & Drag** and drops on release.
- **Smooth Scrolling & Directional Swipes**: Two-finger vertical movement accumulates smooth Windows wheel notches; fast horizontal two-finger flicks trigger browser Back (`Alt+Left`) and Forward (`Alt+Right`).
- **System Tray Background Mode**: Runs with the camera preview hidden by default (`SHOW_PREVIEW = False`) so your desktop stays uncluttered, with a live **On-Screen Gesture Indicator** pill at the top-center of the screen.
- **Air Keyboard**: Non-focus-stealing floating QWERTY keyboard (`WS_EX_NOACTIVATE`) you can operate directly with the air cursor without stealing focus from your active app.
- **Virtual Buttons Toolbar**: Floating non-focus-stealing quick actions (`Copy`, `Paste`, `Vol -`, `Vol +`, `Keyboard`, `Air Draw`, `Clear`, `Pause`, `Lock`, `Sleep`, `Quit`).
- **Air Drawing Overlay**: Transparent click-through full-screen canvas (`WS_EX_TRANSPARENT`) for drawing cyan strokes with your index finger and lifting the pen with a pinch.
- **Two-Hand Gesture Recognition**: Supports two-hand spread/pinch **Zoom (`Ctrl+=` / `Ctrl+-`)** and two-hand **Lock Screen** (`LockWorkStation`).
- **Hand Rotation & Quick Launchers**: Tilt your open hand left/right for native hardware volume steps, wave **"Tata"** side-to-side to close the active tab (`Ctrl+W`) or standalone app (`Alt+F4`), or hold single-finger gestures to open Chrome, YouTube, WhatsApp, or Movierulz search.
- **Custom Gestures (`custom_gestures.json`)**: Map any finger combination (`T`, `I`, `M`, `R`, `P`) to hotkeys, URLs, or commands and reload them live from the System Tray.
- **Simple vs. All-Shortcuts Toggle**: Uncheck **Advanced Gestures (All Shortcuts)** in the System Tray anytime to restrict tracking to core mouse/scroll/close/pause gestures.

---

## 3. Hand Gesture Controls

### Core Gestures

| Gesture | Action | Notes |
| :--- | :--- | :--- |
| **1 finger up** (Index alone) | Move cursor | Uses blended tip/PIP aim and One-Euro smoothing |
| **Index + Thumb** (single touch) | Right click | Fires after double-tap window (`0.60s`) |
| **Index + Thumb** (double touch) | Left click / Open | Auto double-clicks on Desktop & File Explorer |
| **Index + Thumb** (hold `0.48s`) | Click and drag | Release fingers to drop |
| **2 fingers up** (Index + Middle, up/down) | Scroll up / down | Accumulated Windows wheel units |
| **Open hand wave** ("Tata" side-to-side) | Close tab / app | `Ctrl+W` for browsers/editors/Explorer, `Alt+F4` otherwise |
| **Closed fist** (hold `0.42s`) | Pause / resume tracking | Edge-triggered toggle |
| **Thumb + Pinky out** (Shaka sign, hold `1.0s`) | Stop & Quit FingerTips | Works even while paused |

### Advanced Shortcuts & Two-Hand Gestures

| Gesture | Action |
| :--- | :--- |
| **Index + Middle up, Middle + Thumb touch** | Double-click (open app / folder) |
| **Thumb + Ring touch** (Index & Middle up) | Copy (`Ctrl + C`) |
| **Thumb + Pinky touch** (Index & Middle up) | Paste (`Ctrl + V`) |
| **Little finger (Pinky) up alone** (hold `0.45s`) | Open YouTube in Chrome |
| **Thumb finger out/up alone** (hold `0.45s`) | Open Movierulz search in Chrome |
| **Reverse thumb (Thumbs down) alone** (hold `0.45s`) | Open WhatsApp (Desktop app if installed, else WhatsApp Web) |
| **Middle finger up alone** (hold `0.45s`) | Open Google Chrome |
| **3 fingers up** (Index + Middle + Ring, hold `0.45s`) | Show / Toggle Desktop (`Win + D`) |
| **Index + Pinky up** (Rock sign, hold `0.45s`) | Switch Window (`Alt + Tab`) |
| **Middle + Ring + Pinky up** (hold `0.45s`) | Screenshot Snip (`Win + Shift + S`) |
| **All 4 fingers tilted Left / Right** (`22°`, `0.25s`) | Volume Down / Volume Up |
| **2 fingers fast flick Left / Right** | Browser Back (`Alt+Left`) / Forward (`Alt+Right`) |
| **2 Hands: Both Fists** (hold `0.85s`) | Lock Screen (`LockWorkStation`) |
| **2 Hands: Open Palms spread / pinch** | Zoom In (`Ctrl + =`) / Zoom Out (`Ctrl + -`) |
| **Custom gestures** (`custom_gestures.json`) | Default: `I+R` → `Ctrl+T` (New Tab), `T+I+P` → `Ctrl+Shift+Esc` (Task Manager) |

---

## 4. Screenshots & Demo Instructions

- **Top-Center Indicator Pill**: Displays live status (`AIR MOUSE | Move Cursor`, `PAUSED | ...`, `Hold to Stop (0.7s)`).
- **Show Live Camera Preview**: Right-click the **FingerTips** icon in the Windows System Tray (bottom-right taskbar) and select **Show Camera Preview** to display the webcam feed with:
  - Green/orange center ROI rectangle
  - 21-point hand skeleton landmarks
  - Active gesture label & FPS counter
  - Bottom `Fingers: T I M R P` detection HUD
- Press `Q` on the preview window (or uncheck in the tray) to hide it again without closing the app. *(No screenshot or GIF files are committed in this repository; you can capture a preview clip and link it here.)*

---

## 5. Technologies Used

- **Python 3** (`3.10+`, tested on `3.13.3`)
- **OpenCV (`opencv-python`)** — Webcam capture (`CAP_DSHOW`), frame mirroring, preview HUD rendering
- **MediaPipe Hands (`mediapipe`)** — 3D hand landmark detection (`mp.solutions.hands` and `mediapipe.tasks.vision.HandLandmarker`)
- **PyAutoGUI & Windows Win32 (`ctypes`, `winreg`)** — Cursor positioning, clicks, hotkeys, media volume keys, foreground window inspection, lock/sleep APIs
- **Tkinter** — Layered transparent & non-focus-stealing overlays (`overlay_hud.py`)
- **pystray & Pillow** — Windows System Tray menu and `.ico` rendering
- **PyInstaller** (optional) — Single-file `--windowed` `.exe` packaging (`FingerTips.spec`)

---

## 6. Requirements

- Windows 10 or Windows 11
- Built-in or USB webcam
- Python 3.10+ (3.13 recommended)
- Python packages listed in [`requirements.txt`](requirements.txt):
  - `opencv-python>=4.9.0`
  - `mediapipe>=0.10.14`
  - `pyautogui>=0.9.54`
  - `pystray>=0.19.5`
  - `pillow>=10.0.0`

---

## 7. Installation

1. **Clone the repository**:

   ```powershell
   git clone https://github.com/NVivek454/fingertips-gesture-control.git
   cd fingertips-gesture-control
   ```

2. **Create and activate a virtual environment**:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   > If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.\.venv\Scripts\activate.bat` in Command Prompt.

3. **Install dependencies**:

   ```powershell
   pip install -r requirements.txt
   ```

---

## 8. Usage

- **Run via Python**:
  ```powershell
  python gesture_control.py
  ```
- **Run silently (no console window)**:
  Double-click [`Start_FingerTips.bat`](Start_FingerTips.bat).
- **Build standalone Windows `.exe` (optional)**:
  First run `python gesture_control.py` once (if using MediaPipe Tasks) so `models/hand_landmarker.task` is downloaded, then build:
  ```powershell
  pip install pyinstaller
  pyinstaller --noconfirm FingerTips.spec
  ```
  Run [`Install_Shortcuts.bat`](Install_Shortcuts.bat) afterward to create Desktop and Start Menu shortcuts with the global **`Ctrl + Alt + F`** launch hotkey.
- **Stop FingerTips**: Hold the **Thumb + Pinky (Shaka)** gesture for `1.0s`, click **Quit** on the Virtual Buttons bar, or right-click the **System Tray icon → Quit**.

---

## 9. API Configuration

- **Local Processing (No Cloud API Keys Required)**: All hand tracking runs locally using MediaPipe (`hand_landmarker.task` is downloaded automatically on first run from Google's public MediaPipe model storage if `mediapipe.tasks` is active).
- **MediaPipe Dual-API Support**: `HandTracker` in [`gesture_control.py`](gesture_control.py) automatically selects `mp.solutions.hands` when available or `mediapipe.tasks.vision.HandLandmarker` in `VIDEO` mode on newer MediaPipe releases (`>=0.10.14` / `1.5.0`).
- **Windows APIs (`ctypes` / `winreg`)**: Uses `SetCursorPos`, `keybd_event`, `GetForegroundWindow`, `GetWindowTextW`, `GetClassNameW`, `LockWorkStation`, `SetSuspendState`, and `HKEY_CLASSES_ROOT\whatsapp` detection.
- **Environment File**: [`.env.example`](.env.example) is provided as a template if you extend the app with future local environment overrides; real `.env` files are excluded by [`.gitignore`](.gitignore). Currently, no `.env` file or API key is required by the application.
- **Tuning**: All sensitivity, One-Euro filter, ROI, pinch, and cooldown constants are grouped in the `CONFIGURATION` block at the top of [`gesture_control.py`](gesture_control.py).

---

## 10. Project Structure

```text
fingertips-gesture-control/
├── gesture_control.py      # Main tracker, One-Euro filter, gesture state machine, tray loop
├── overlay_hud.py          # Tkinter overlays (indicator pill, virtual buttons, air keyboard, air draw)
├── custom_gestures.py      # JSON custom gesture loader & executor
├── custom_gestures.json    # Editable user gesture mappings (T, I, M, R, P signatures)
├── fingertips.ico          # Custom Windows app & tray icon
├── FingerTips.spec         # PyInstaller build specification
├── Start_FingerTips.bat    # Silent launcher using pythonw.exe
├── Install_Shortcuts.bat   # Creates Desktop & Start Menu shortcuts (Ctrl+Alt+F)
├── requirements.txt        # Python package dependencies
├── .env.example            # Placeholder environment variable template
├── .gitignore              # Excludes .venv, build/dist, models, cache, .env, .lnk, logs
└── README.md               # Documentation
```

---

## 11. Architecture

1. **Tracking Thread (`tracking_loop`)**: Captures frames from OpenCV (`CAP_DSHOW`, `BUFFERSIZE=1`), mirrors frames, runs `HandTracker.detect_all()` for up to 2 hands, and feeds normalized 3D landmarks into `GestureController.update_hands()`.
2. **Gesture State Machine (`GestureController`)**: Evaluates 2-hand gestures, closed-fist pause, Shaka quit, Air Draw mode, 3D joint-angle finger states, pinch hysteresis/double-tap timers, tilt volume, launchers, directional swipes/scroll, One-Euro cursor smoothing, and custom gestures.
3. **UI Thread (`OverlayManager`)**: Runs Tkinter `mainloop()` on the main thread and consumes thread-safe commands from `queue.Queue` to update the click-through indicator pill, Air Keyboard, Virtual Buttons, and Air Drawing canvas.
4. **System Tray Thread (`pystray.Icon`)**: Provides live toggles for Pause, Advanced Gestures, Air Keyboard, Virtual Buttons, Air Drawing, Preview Window, Custom Gesture reload, Lock, Sleep, and Quit, guarded by a Windows single-instance mutex (`FingerTipsGestureAppMutex`).

---

## 12. Security

- **100% Local Execution**: Webcam frames are processed in memory on your machine and never stored on disk or transmitted over the network.
- **No Embedded Credentials**: Source files contain no API keys, passwords, tokens, or personal filesystem paths; `.env`, `.lnk`, and `.log` files are excluded in [`.gitignore`](.gitignore).
- **Cursor Corner Safety**: Screen mapping clamps cursor coordinates `2px` inside screen borders (`2 .. screen-3`), preserving PyAutoGUI's failsafe while preventing accidental corner lockups.
- **Single-Instance Guard**: Uses a Windows named mutex to prevent conflicting duplicate instances from competing for webcam access.

---

## 13. Troubleshooting

- **Webcam fails to open**: Close other apps using the camera (Zoom, Teams, Camera app) or change `CAMERA_INDEX` (`0` → `1`) in [`gesture_control.py`](gesture_control.py).
- **Gestures or clicks feel too sensitive / hard to trigger**: Right-click the System Tray icon → **Show Camera Preview** to verify the `Fingers:` HUD and ROI box, then tune `PINCH_THRESHOLD`, `PINCH_RELEASE_THRESHOLD`, or `ONE_EURO_MIN_CUTOFF` in [`gesture_control.py`](gesture_control.py).
- **Accidental shortcut triggers while pointing**: Uncheck **Advanced Gestures (All Shortcuts)** in the System Tray menu to keep only core mouse, scroll, close, pause, and quit gestures active.
- **Chrome doesn't open on launcher gestures**: Ensure Google Chrome is installed in a standard path (`Program Files`, `Program Files (x86)`, or `%LOCALAPPDATA%`); otherwise FingerTips falls back to your default browser for URLs.
- **Startup errors in windowed mode**: Check `fingertips_error.log` in the application folder (also surfaced via a native Windows error dialog).

---

## 14. Future Improvements

- In-app GUI settings editor for sensitivity, ROI margins, and custom gesture recording
- Optional Windows Startup toggle directly from the System Tray menu
- Visual on-screen feedback bar for gesture hold countdowns and drag state
- Automated unit test suite under `tests/` and demo GIF/screenshots in `README.md`

---

## 15. Third-Party Credits & Licenses

> No repository license file has been added yet.

| Dependency / Asset | Author / Source | License |
| :--- | :--- | :--- |
| `opencv-python` (`5.1.0.95`) | OpenCV / Olli-Pekka Heinisuo | Apache 2.0 |
| `mediapipe` (`1.5.0`) & `hand_landmarker.task` | Google MediaPipe Authors | Apache 2.0 |
| `PyAutoGUI` (`0.9.54`) | Al Sweigart | BSD |
| `pystray` (`0.19.5`) | Moses Palmér | LGPLv3 |
| `Pillow` (`13.0.0`) | Jeffrey 'Alex' Clark & Contributors | MIT-CMU |
| `Tkinter` / `ctypes` / `winreg` | Python Software Foundation | PSF License |
