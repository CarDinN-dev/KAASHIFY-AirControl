# KAASHIFY AirControl · Changelog

## 1.2.2 · December 17, 2026

- Recognize smaller two-palm spreads and use the settled hand positions for reverse zoom.
- Keep two-handed clenches from grabbing windows. Suppress accidental window flicks as a drag ends.

## 1.2.1 · local build

- Count short pinches that finish on the confirmation boundary. Detect fingertip contact with other fingers extended.
- Include the start of a V scroll and let Media and Presentation swipes work with the dominant palm open.
- Show window gesture availability on Dashboard and Live Tracking. Keep the last click, drag or scroll visible while pointing.

## 1.2.0 · local build

- Added isolated Practice, live dashboard landmarks, guidance, calibration by profile and camera, and optional advanced window controls.
- Added custom gesture sequences, sample review, conflict checks and export without samples.
- Made delayed inputs cancellable, checked their targets, improved confirmation contrast and synchronized profile displays.
- Added local draft retention, timing guardrails, latency percentiles, keyboard dwell feedback and recovery for malformed database rows.

## 1.1.0

- Hold a fist to shrink the active window and keep it usable. Throw sideways to maximize it on the next display, or flick up to restore it on the current display.
- Smooth pointing and dragging between camera frames. A single brief neutral reading no longer restarts pointing confirmation.
- Keep existing profiles, explicit minimize actions and standalone monitor gestures.

## 1.0.4

- **Windows installer refresh, December 14, 2026.** The Start menu and desktop shortcuts now use a dedicated KAASHIFY icon so the taskbar picks up the new logo after an upgrade. The application executable and portable ZIP are unchanged.
- Open your fist as you lift or flick an open palm up later to restore the last window minimized by AirControl. Normal and maximized windows keep their placement.
- Keep upward flicks separate from stationary releases, sideways monitor moves, two-hand gestures and stale windows.
- Introduced the KAASHIFY mark across Windows, the dashboard, overlay, floating keyboard and installer. Added a local legal information viewer and updated the gesture guide.

## 1.0.3

- Added Window gestures to the Desktop dashboard. A steady dominant fist minimizes the active window once. A quick open-palm flick moves it left or right between displays.
- Removed fist pause in every mode. The emergency shortcut and Pause commands button remain available.
- Fixed Minimize window for maximized apps, including existing bindings and macros.

## 1.0.2

- Ended PowerPoint slide shows with one AirControl gesture even while the laser pointer is active.

## 1.0.1

- Corrected dominant-hand recognition by running inference before mirroring the preview.
- Added feedback when gestures are armed or waiting for the selected hand.
- Corrected startup when Windows cannot register an emergency shortcut.
- Kept natural pointing separate from a resting thumb, and a thumbs-up separate from the pause fist.
- Spaced the native clicks so Windows delivers a double-click event.

## 1.0.0

- Added local hand tracking, Windows pointer and command control, configurable modes, foreground profiles and emergency stop.
- Added gesture training, validated import and export, macro editing and an English virtual keyboard.
- Added camera calibration, tracking and performance views, an optional overlay and dark and light themes.
- Added Windows packaging, reproducible dependency locks, tests and publication-free CI.
