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

After a successful minimize request, the output layer remembers one window handle and its process and thread IDs in memory. Restore checks the owner and minimized state before issuing the native restore command. Windows retains the placement and maximized state. A closed or already restored target is discarded. Moving between monitors checks the actual monitor bounds first to prevent wraparound.

The MediaPipe task is isolated behind the tracker class. OpenCV Zoo's palm and hand ONNX models are the primary alternative if equivalent benchmarks justify maintaining their preprocessing and tracking pipeline. CPU inference avoids requiring a specific graphics stack. Native Win32 is accessed directly via ctypes. No automation package, scripting runtime, local web server or remote inference is required.
