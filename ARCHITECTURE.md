# KAASHIFY AirControl architecture

AirControl is a per-user Windows 11 x64 application. PySide6 provides the desktop UI, OpenCV reads the camera, and the bundled MediaPipe Hand Landmarker runs on the CPU. The app uses Win32 for virtual-desktop pointer coordinates, shortcuts and system commands. SQLite stores local profiles, settings and derived training examples.

## Execution path

1. The capture thread timestamps camera-native frames and overwrites a single latest-frame slot.
2. A separate worker consumes the latest frame in MediaPipe VIDEO mode. It preserves the model's handedness result and mirrors the landmarks and preview together for pointer control. It publishes a single snapshot with landmarks, handedness, rate and timing.
3. The UI timer checks snapshot age, selected hand and application state before feeding landmarks to the gesture engine. The engine normalizes hand geometry, smooths pointer coordinates using a One Euro filter, confirms poses over time, and emits typed intents.
4. A command gate handles built-in actions, scheduled macro steps and confirmation. It releases owned input and clears pending steps on state changes, loss, stale frames or failure. The global stop hotkey reaches the window thread independently of the camera and inference workers.

Profiling and training consume the same snapshots. Training uses a small local template classifier with pose normalization and time resampling. Export and import use a versioned JSON format with schema checks and bounded sizes. Camera frames are ephemeral and never persisted by the app.

## Desktop windows

The optional Desktop window controls run only for an enabled Desktop profile. A fist latches after a short hold. A rolling 280 ms trajectory distinguishes a sideways palm flick from an upward lift. The lift can start from a closed fist or an open palm. Two-hand shortcuts have their own motion history. A half-second cooldown prevents a return movement from immediately issuing another flick.

The fist grabs the active resizable window. The output layer saves its handle, process and thread IDs, monitor and native placement in memory. A sideways throw places the saved window maximized on the nearest display in that direction. An upward flick restores the saved placement on the current display. Both check window ownership and state first. Standalone flicks retain the Windows move shortcut and monitor boundary check. Explicit minimize actions have separate restore history.

The controller runs gesture recognition once per fresh snapshot. On intervening UI ticks it interpolates toward the latest filtered pointer position over at most one 15 FPS frame. It never predicts past the target. One brief neutral frame preserves pointing confirmation. Missing or stale tracking cancels interpolation and releases held input.

The MediaPipe task is isolated behind the tracker class. OpenCV Zoo's palm and hand ONNX models are the primary alternative if equivalent benchmarks justify maintaining their preprocessing and tracking pipeline. CPU inference avoids requiring a specific graphics stack. Native Win32 is accessed directly via ctypes. No automation package, scripting runtime, local web server or remote inference is required.

## 1.2.0 additions

Practice pauses the real controller. A separate controller sends pointer and window intents to a Qt practice surface. Mapped commands terminate at preview before scheduling, so website and application launch paths are never reached. The real controller remains paused on exit.

Delayed input keeps the original window handle and process/thread identity. Confirmation restores the target, and targeted input checks it again at dispatch. An explicit different foreground executable can authorize a cross-app step. Follow-up clicks and PowerPoint Escape use the same cancellable schedule. Monitor brightness uses a background worker and a cancellation event checked before writing.

Advanced Desktop controls are opt-in. The controller tracks the grab origin, fist spacing and pending throw. One saved native placement supports undo after a move, snap or throw. Calibration overrides live in SQLite by profile name and camera index. Legacy global calibration is the fallback. Malformed rows are preserved in the recovery table. Custom sequences use two unassigned saved models on the same hand within a two-second window.
