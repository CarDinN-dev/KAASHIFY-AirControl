<p align="center">
  <img src="aircontrol/assets/icon.png" width="80" height="80" alt="KAASHIFY">
</p>
<h1 align="center">KAASHIFY AirControl</h1>
<p align="center"><strong>Your hands. Your command.</strong><br>Designed and developed by KAASHIFY</p>
<p align="center">
  <a href="https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/KAASHIFY-AirControl-Setup.exe"><strong>Download for Windows 11 x64</strong></a> ·
  <a href="https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/KAASHIFY-AirControl-Portable.zip">Portable ZIP</a> ·
  <a href="https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/SHA256SUMS.txt">SHA-256 checksums</a>
</p>

Control your Windows desktop with a webcam. Point to move the cursor, pinch to drag a file, or flick a window to your other monitor. Tracking and gesture training run locally. The camera and commands start off.

![KAASHIFY AirControl dashboard with Desktop mode, camera status and window controls](docs/screenshots/dashboard.png)

## Get started

1. **Install 1.0.4** using the [Windows installer](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/KAASHIFY-AirControl-Setup.exe). Select the optional desktop shortcut or launch **KAASHIFY AirControl** from Start. For portable use, extract the **whole ZIP** and open `KAASHIFY-AirControl.exe` beside its `_internal` folder.
2. **Set your dominant hand** in Settings. In Desktop mode, turn on **Dashboard → Quick controls → Window gestures**.
3. **Select Start camera**, check your hand in Live Tracking and select **Activate commands**. Hold an open palm in view until you see **Gestures armed**. Focus the window you want to control.

Press **Ctrl+Alt+F10** to pause commands and release held input. If another program owns that shortcut, use the fallback shown in the sidebar. **Stop camera** also closes the camera.

**Still seeing the old taskbar icon?** Quit AirControl, download the [refreshed 1.0.4 installer](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/KAASHIFY-AirControl-Setup.exe), run it over your existing installation and reopen AirControl from Start. Your settings are preserved.

These downloads are unsigned. To verify a file, run `Get-FileHash .\KAASHIFY-AirControl-Setup.exe -Algorithm SHA256` in its folder and compare the result with [SHA256SUMS.txt](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/SHA256SUMS.txt). Use the ZIP filename for the portable edition.

## Try the window gestures

![Demonstration of a fist minimizing a window, a lifted palm restoring it and sideways flicks moving it between displays](docs/window-gestures.svg)

| Try this with your dominant hand | Result |
| --- | --- |
| ✊ Hold a fist steady for about a third of a second | Minimize the active window once. |
| ✊ → ✋ ↑ Open your fist as you lift | Restore the window with its previous size, display and maximized state. |
| ✋ ↑ Already opened your hand? Flick up later | Restore the last window AirControl minimized in this session. |
| ✋ ← or → Flick an open palm sideways | Move the window one display over. At the outer edge it stays put. |

Keep the other hand out of view during flicks. Move about one fifth of the preview in a quarter of a second, then wait half a second before another flick. Opening your hand in place leaves the window minimized. Use the taskbar to restore an earlier window.

## More ways to control your PC

- **Point and click.** Use your index finger to aim, pinch to click or hold to drag. Scroll with two raised fingers. Calibrate your reach and choose a display.
- **Control playback or slides.** Use your other hand to pause music, skip a track, adjust volume, navigate slides or switch on the presentation pointer.
- **Adapt controls to each app.** Use Desktop, Media, Presentation, Gaming, Accessibility and Custom profiles. Assign keys and mouse actions to games that accept ordinary Windows input.
- **Teach new gestures.** Record examples in Gesture Studio, test matches, then connect a gesture to a shortcut or a sequence in Automation Studio.
- **Type on screen.** Use the floating keyboard with pinch or dwell. The optional overlay shows tracking status without the camera image.

| [Gesture Studio](docs/screenshots/gesture-studio.png) | [Automation Studio](docs/screenshots/automation-studio.png) |
| --- | --- |
| ![Train and test a gesture](docs/screenshots/gesture-studio.png) | ![Build a sequence of actions](docs/screenshots/automation-studio.png) |

[Gesture guide](USER_GUIDE.md) · [Gesture library](docs/screenshots/gesture-library.png) · [Light theme](docs/screenshots/dashboard-light.png) · [Floating keyboard](docs/screenshots/floating-keyboard.png)

## Privacy and verification

AirControl processes camera frames in memory. Settings, calibration and derived training examples stay in your Windows account. Review exported profiles before sharing them. Screenshots and workstation locking require confirmation.

[Verification report](docs/FEATURE_TEST_REPORT.md) · [Package checks](docs/RELEASE_VALIDATION.md) · [Performance](BENCHMARKS.md) · [Security](SECURITY.md) · [Build from source](DEVELOPMENT.md) · [Release history](CHANGELOG.md)

## License

© 2026 KAASHIFY. The original code is available under the [Apache License 2.0](LICENSE). KAASHIFY names, logos, icons and wordmarks are excluded from the code license. Bundled libraries and models retain their [own licenses and notices](THIRD_PARTY_LICENSES.md).
