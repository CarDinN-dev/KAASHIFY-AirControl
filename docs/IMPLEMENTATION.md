# KAASHIFY AirControl 1.1.0 · Implementation checklist

| Area | Implemented | Verification and remaining work |
| --- | --- | --- |
| Local camera and inference | Two-hand task model, 21 landmarks, handedness, relative depth, finger angles and palm normal, bounded capture and inference, contrast enhancement, adaptive sizing and calibration | Bundled CPU model and real camera measured. GPU inference and 60 FPS validation remain open. |
| Gesture pointer | Point, four pinch variants, calibrated mapping, smoothing, precision, drag, two-axis scroll, dominant-hand switch, selectable display | Automated intent and Win32 packet checks. Native pointer mapping passed on two displays at different scales. Long-session cursor comfort and live cross-display gestures need hands-on testing. |
| Windows control | Windows shortcuts, desktop switching, snap, notifications, lock, snipping, Explorer, search, zoom, media, presentation, DDC/CI brightness | Automated dispatch and real keyboard delivery. App-specific shortcuts, brightness support and OS prompts depend on the target. |
| Desktop window gestures | Fist to shrink, upward flick to restore, sideways throw to maximize on the next display, standalone flick to move | Recorded landmarks drove normal and maximized windows on both displays. Both outside edges stayed put. See the [verification report](FEATURE_TEST_REPORT.md). |
| Two hands and modes | Off-hand holds and swipes, two open palms for zoom and window operations, six modes, foreground profiles | Automated shortcut and pose cases. Two-handed accuracy under real motion awaits a labeled session. |
| Gesture Studio | Static and dynamic templates, examples and background samples, leave-one-out scoring, confidence threshold, command assignment, derived local data | Validated model storage and matching with automated samples. No real-world generalization claim. |
| Automation Studio | Editable ordered steps, timing, foreground conditions, built-in actions, chords, mouse steps, websites and local apps | Tests cover sequence timing, foreground checks, cancellation and expiring confirmation. |
| Desktop UI | Thirteen pages, camera and command state indicators, keyboard navigation, dark/light themes, click-through status overlay and optional landmarks | Screenshots use the real Qt window. Narrator and broad accessibility testing remain open. |
| Virtual keyboard | English layout, numbers, symbols, Enter/Backspace, transient modifiers, size, position, pinch and optional dwell | Native printable and modifier injection verified. Gesture-driven keyboard workflows need hands-on validation. No word suggestions. |
| Privacy and security | Off at launch, local processing, explicit activation, emergency stop, disconnection/staleness handling, validated imports, optional tray/startup | Automated safety checks and Windows event smoke. App is unsigned. No independent penetration test or native dependency audit was performed. |
| Windows delivery | Windows x64 executable, installer, portable ZIP, bundled model and notices, icon, shortcuts and uninstaller | See [package verification](RELEASE_VALIDATION.md) for the exact build and installation checks. |

See [benchmarks](../BENCHMARKS.md) for the measured results and [security](../SECURITY.md) for application boundaries. The [user guide](../USER_GUIDE.md) describes first run, calibration and removal.
