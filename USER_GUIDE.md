# KAASHIFY AirControl 1.1.0 · Gesture guide

**Your hands. Your command.**  
Designed and developed by KAASHIFY · © 2026 KAASHIFY

## Install and start

1. Run `KAASHIFY-AirControl-Setup.exe` on Windows 11 x64. Select the desktop shortcut if you want one. The installer registers a Start Menu shortcut and an uninstaller for your Windows account.
2. For portable use, extract the ZIP and run `KAASHIFY-AirControl.exe` from the extracted folder. Keep its `_internal` directory beside it. Portable and installed builds share per-user settings unless you pass `--data-directory`.
3. On **Live Tracking**, select **Start camera**. If the preview stays blank, check the camera index in **Camera Calibration**, close other camera apps, and enable desktop-app access in Windows camera privacy settings.
4. In good front lighting, hold one hand facing the webcam, with the whole hand visible. Choose the matching dominant hand in **Settings**. Activate commands from **Live Tracking** or the **Dashboard**.

| State | Behavior |
| --- | --- |
| Disabled | Camera off. Gesture commands paused. |
| Standby | Camera preview and tracking available. Gesture commands paused. |
| Active | Tracks the dominant hand and executes mapped gestures. |
| Training | Records derived landmarks or calibrates the pointer. Gesture commands paused. |

Press **Ctrl+Alt+F10** anywhere on the ordinary Windows desktop or select **Pause commands**. If another app owns the shortcut, AirControl displays the registered fallback in the sidebar. Hand movements never pause gesture controls. Choose **Stop camera** to close the camera. Returning to Active is an explicit action after each pause.

## Grab, throw and restore windows

In **Desktop** mode, turn on **Dashboard → Quick controls → Window gestures**. The setting is saved on this PC. Start the camera, activate commands and show your dominant open hand until the status reads **Gestures armed**. Focus the app you want to control.

| Goal | Dominant hand | What to expect |
| --- | --- | --- |
| Grab | Hold a steady fist for about a third of a second. | The active window shrinks and remains usable. Opening your hand in place leaves it small. |
| Throw left or right | Open your fist as you throw sideways, or flick your open palm later. | The grabbed window maximizes on the next display in that direction. |
| Restore | Open as you lift your hand or flick an open palm upward later. | The grabbed window returns to its original size or maximized state on its current display. |
| Move without grabbing | Quickly sweep your open palm toward the destination display. | The active window moves one display over and keeps its window state. |

**Try it with a spare window.** Focus a resizable app and make a fist. Once the window shrinks, open your hand and flick upward to bring it back. Grab it again and throw sideways to your other monitor. If there is no monitor in that direction, the window stays where it is and you can try again.

Move about one fifth of the preview in a quarter of a second. Pause half a second between flicks. Keep your other hand out of view so two-hand shortcuts stay separate. Check **Live Tracking** if the status is waiting for your dominant hand.

AirControl remembers one grabbed window at a time, even if focus changes. A new grab replaces the previous one. The small window uses up to about 35% of the usable width and height, subject to the app's minimum size. Fixed-size windows and tool palettes are skipped. A successful throw or restore ends the grab. The **Minimize window** action remains available for macros.

## Point, click and scroll

- Extend the dominant index finger to move. AirControl smooths pointing and dragging between camera frames. Tracking loss immediately stops motion and releases a drag. Briefly pinch thumb and index finger to left-click. Hold the pinch until a drag starts, move the hand, and open the pinch to drop. Drag from a window edge to resize or across text to select it.
- Relax your pointing finger, then pinch thumb and middle, ring or pinky fingers for right, middle or double-click. Move an index-and-middle V vertically or horizontally to scroll.
- Hold an open off-hand palm while pointing to reduce pointer gain. **Settings** also has persistent precision mode and separate acceleration and scrolling controls.
- In **Camera Calibration**, choose a camera, resolution, rate and destination display. Start the four-second sweep and move your index fingertip across a comfortable rectangle. The app fits the pointer range from the recorded motion. Change camera settings with the camera stopped or restart capture after saving.

## Modes and profiles

Keep the dominant hand visible and relaxed while you use the other hand for shortcuts. Choose a mode in the top bar.

| Mode | Default gestures |
| --- | --- |
| Desktop | Swipe the other palm left or right for virtual desktops, or up for Task View. Spread two palms apart or together to zoom. Move both up to maximize or sideways to snap. |
| Media | Pinch with the other hand to play or pause. Make an off-hand fist to toggle mute. Swipe the other hand horizontally to change track or vertically to change volume. |
| Presentation | Pinch with the other hand to start. Swipe left or right to navigate, show a V for the pointer and make an off-hand fist to end. Keep the slideshow focused. |

For screenshots, assign **Screenshot** to a gesture in **Windows Controls**. Confirm the request and choose the area to capture in the Windows snipping overlay. Commands that target a specific app depend on its shortcuts and focus.

Gaming sends configured keyboard chords and has a configurable gesture pointer. Supported games accept normal Windows input. Accessibility uses pointing, index pinch, tighter reach and longer confirmation. Custom starts with an empty binding list. Edit gesture-to-command bindings on **Windows Controls**. Use **Application Profiles** to select or create a profile, assign a foreground executable and enable automatic switching. Imported profiles begin with mappings disabled. Inspect the bindings and macro steps before enabling them.

## Train a custom gesture

1. Open **Gesture Studio**. Enter a name and choose **Static** or **Dynamic**. Start with an angle that keeps all fingers visible.
2. Record at least three examples. When the status says it is recording, hold the pose for a static sample or finish the full movement within about 1.2 seconds for a dynamic sample. For one-hand gestures, record with the dominant hand. For a two-hand setup with both visible, the studio samples the off-hand.
3. Record unrelated movements as background examples. **Train and test** compares each example with the others and reports the sample counts. Use recordings with different angles and positions, and treat the score as a check on those samples.
4. Adjust the similarity threshold, choose an approved Windows action or macro, then select **Save gesture**. Open **Live Tracking**, activate commands and test the saved gesture.

## Macros, keyboard and overlay

In **Automation Studio**, add steps in order and set an optional delay and foreground executable condition. Each step can send an approved system action or a keyboard chord, open a local executable, or launch an HTTP(S) address. Save the macro and bind it in **Windows Controls**. Sensitive actions display an expiring confirmation. Use your physical mouse or keyboard to confirm while the tracked hand remains in view. Press the emergency shortcut to cancel a pending macro.

In **Virtual Keyboard**, show the floating English keyboard and focus the target application. Point and pinch to use a key. Dwell is optional and only operates while tracking and gesture input are active. The keyboard supports printable English characters and temporary modifier buttons. It does not store typed text.

**Settings** controls the floating status overlay, opacity, position, size, theme, tray operation and startup. The overlay can show landmarks without showing the camera image. Closing to the tray stops the camera and gesture commands. Starting with Windows still opens with controls disabled.

## Uninstall

Open **Settings → Apps → Installed apps → KAASHIFY AirControl → Uninstall**. A portable install can be removed by deleting its extracted folder. Profile and calibration data remain in `%LOCALAPPDATA%\KAASHIFY\AirControl` so they can be reused. To remove them, export any profiles you want to keep, quit AirControl and delete that per-user data folder.
