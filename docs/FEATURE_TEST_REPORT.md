# KAASHIFY AirControl 1.1.0 · Verification report

Windows 11 x64 · December 14, 2026

**All 200 automated tests passed.** The [package report](RELEASE_VALIDATION.md) covers distribution checks.

## Grab, throw and restore

Recorded poses with scripted movement drove a temporary application through the controller on two 1920 × 1080 displays at 150% and 100% scaling. Opening during a rightward throw maximized the window on the second display. A delayed leftward flick maximized it on the first. Opening in place kept the window small. Upward gestures restored normal and maximized windows on both displays within two pixels of the original rectangle.

Standalone flicks moved the active window and stopped at both outside edges. A separate test process enforced a larger minimum window size, restored to its original rectangle and maximized on the other display. Automated tests covered unsupported windows, closed and reassigned handles, focus changes and failed placement.

## Pointer movement

Simulated 15, 30 and 60 FPS input covered slow and fast pointing, dragging, stationary jitter and single clicks. With 30 FPS input, the median movement interval during a steady sweep fell from 32 ms to 16 ms. A single neutral reading during the sweep caused a 32 ms gap, down from 160 ms. Native Windows tests checked both monitor centers, mouse events and emergency stop.

The camera processed 358 frames in 12 seconds and 593 frames in 20 seconds with desktop input disabled. Neither run detected a hand. Live hand comfort and recognition accuracy remain unverified. See [performance measurements](../BENCHMARKS.md).

## Earlier 1.0.4 results

The checks below describe the previous release, which minimized windows on a fist.

### Desktop window gestures

A replay of public hand landmarks with scripted movement went through the gesture engine, controller and Windows output. A temporary application window moved between two 1920 × 1080 displays with 150% and 100% scaling. Each held fist minimized once. Each restore returned the same window to the foreground. The test compared the window rectangle before and after, with a tolerance of two pixels, and checked the display and maximized state.

| Starting placement | Restore gesture | Result |
| --- | --- | --- |
| Left display, maximized | Open fist while lifting | Passed |
| Left display, normal | Open in place, wait, flick up | Passed |
| Right display, normal | Open fist while lifting | Passed |
| Right display, maximized | Open in place, wait, flick up | Passed |

- A left flick at the left edge stayed on the left display. A right flick moved to the right display. A second right flick stayed there. A left flick returned to the left display.
- Slow palm travel and a brief fist generated zero native window actions. Opening in place left the window minimized until the upward flick.
- Automated cases covered repeats, jitter, a one-frame jump, diagonal and downward movements, dropped frames, dragging, two-hand motion, hand selection, disabled profiles and changes of mode. Restore tests covered closed, already restored and reassigned windows, replacing the last target and failed commands.

### Camera and recognition

The physical webcam ran at 640 × 480 with desktop output disabled. It processed 241 frames over eight seconds normally and 151 frames over five seconds with contrast enhancement. Neither run dropped a frame. No hands appeared in these benchmark runs and no camera images were saved. The model detected hands in all 80 repeated public fixture frames and none of 12 blank frames. See [timings](../BENCHMARKS.md).

The new restore motions were checked with scripted trajectories over recorded landmarks. Live performance with an individual's hand, camera angle and lighting remains unmeasured for this version.

### Windows end-to-end checks

| Area | Observed result |
| --- | --- |
| Pointer and keyboard | Both display centers reached. A temporary field received text and Ctrl+A replacement. A scratch window received left, right, middle and double clicks, a drag and both scroll axes. |
| Pause | Ctrl+Alt+F10 stopped active commands while a different window had focus. The failed-hotkey regression case kept activation disabled. Hand movements did not pause commands. |
| Screenshot | The command required confirmation. Snipping Tool returned a 370 × 160 region with the expected test color. The first attempt failed validation. The test now waits for rendering and restores the clipboard even after an image mismatch. The repeat passed. |
| Media | An isolated local audio session received pause, play, next and previous. Volume changed in both directions, mute toggled twice and the original endpoint state was restored. |
| Presentation | A temporary PowerPoint deck started at slide 1, advanced to 2, returned to 1, changed pointer mode and exited. The first pointer check failed with the pointer hidden. The test now positions the pointer on the slide and waits for the mode change, then restores its position. |
| Gaming | A local test game received mapped Right, Space and left-click commands. The player moved 30 pixels and scored twice. Other games may handle injected input differently. |
| Brightness | One display accepted a DDC/CI brightness change and returned to its original value. The other did not expose compatible control. |
| Workstation lock | Automated tests verified the confirmation gate, expiration and dispatch with a substitute. This release check did not lock an interactive session. |

### Application checks

- All 13 pages, six modes, the saved Window gestures setting, themes, overlay, tray behavior, keyboard modifiers and dwell were tested. The startup registration test used an isolated substitute.
- Calibration and reset, static and dynamic examples, training, matching, assignment, profile storage, validation, import and export, foreground switching, macro delays and confirmation were exercised. Application and website launch steps were routed to test substitutes.
- Dependency consistency passed for 77 packages. The advisory audit reported no known findings for the 21 runtime and 77 development packages at the time of testing. The regenerated [software bill of materials](SBOM.cdx.json) matched the release copy. This check excludes a separate audit of native libraries or model internals.

[Run the tests](../DEVELOPMENT.md) · [Gesture guide](../USER_GUIDE.md) · [Implementation details](IMPLEMENTATION.md) · [Security](../SECURITY.md)
