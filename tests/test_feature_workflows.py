import os
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDialog, QLabel, QLineEdit, QPushButton, QTextBrowser

from aircontrol.app import MainWindow
from aircontrol.control import Commands, Controller, State
from aircontrol.gestures import GestureEngine, Hand, Intent
from aircontrol.pages import NAVIGATION
from aircontrol.profiles import DEFAULTS, MODES, default_profile, validate_profile
from aircontrol.windows import ACTIONS, ACTION_KEYS, Windows, keycodes
from test_gestures import Pose, arm, hand_points
from test_control import Output, snapshot


@pytest.fixture(scope="module")
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt, tmp_path):
    app = MainWindow(tmp_path)
    app.timer.stop()
    try:
        yield app
    finally:
        app.cleanup()
        app.deleteLater()
        qt.processEvents()


def press(page, caption):
    matches = [widget for widget in page.findChildren(QPushButton) if widget.text() == caption]
    assert len(matches) == 1
    matches[0].click()


def test_offscreen_startup_and_all_pages(window):
    assert window.controller.state is State.DISABLED
    assert not window.active_button.isEnabled()
    for title, _ in NAVIGATION:
        window.navigate(title)
        assert window.title == title
    for mode in MODES:
        window.select_mode(mode)
        assert window.profile["mode"] == mode


def test_kaashify_icons_and_local_notices(window):
    from aircontrol import BYLINE, COPYRIGHT, PRODUCT, TAGLINE, VERSION
    assert window.windowTitle() == PRODUCT
    for icon in (window.windowIcon(), window.keyboard.windowIcon(), window.overlay.windowIcon(), window.tray.icon()):
        assert not icon.pixmap(32, 32).isNull()
        assert icon.cacheKey() == window.windowIcon().cacheKey()
    window.navigate("About")
    labels = " ".join(item.text() for item in window.page.findChildren(QLabel))
    assert all(value in labels for value in (PRODUCT, TAGLINE, VERSION, BYLINE, COPYRIGHT))
    assert "powered by" not in labels.lower()
    press(window.page, "Open third-party notices")
    dialog = window.findChild(QDialog)
    notices = dialog.findChild(QTextBrowser).toPlainText()
    assert all(value in notices for value in ("KAASHIFY", "Apache", "LGPL", "MediaPipe"))
    press(dialog, "Close")


def test_kaashify_windows_metadata():
    from PIL import Image
    from aircontrol import APP_ID, COPYRIGHT, PRODUCT, VERSION
    from aircontrol.visuals import ASSETS
    packaging = Path(__file__).resolve().parents[1] / "packaging"
    setup = (packaging / "AirControl.iss").read_text(encoding="utf-8-sig")
    version = (packaging / "version.txt").read_text(encoding="utf-8")
    assert all(item in setup and item in version for item in (PRODUCT, VERSION, COPYRIGHT))
    shortcuts = [line for line in setup.splitlines() if line.startswith('Name: "{auto')]
    assert len(shortcuts) == 2
    assert '#define BrandIcon "KAASHIFY-AirControl.ico"' in setup
    for shortcut in shortcuts:
        assert f'AppUserModelID: "{APP_ID}"' in shortcut
        assert r'IconFilename: "{app}\{#BrandIcon}"' in shortcut
    with Image.open(ASSETS / "icon.ico") as icon, Image.open(ASSETS / "icon.png") as mark:
        assert icon.size == mark.size == (256, 256) and icon.tobytes() == mark.tobytes()
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= icon.ico.sizes()


def test_unavailable_emergency_shortcut_keeps_activation_disabled(window):
    window.hotkey = ""
    window.controller.state_to(State.STANDBY)
    window.refresh()
    window.toggle_active()
    assert not window.active_button.isEnabled() and window.controller.state is State.STANDBY
    assert "unavailable" in window.info.text().lower()


def test_window_controls_are_desktop_only_and_persist(window):
    toggle = next(item for item in window.page.findChildren(QCheckBox) if item.text() == "Window gestures")
    assert not toggle.isChecked() and not window.page.window_controls.isHidden()
    window.controller.gesture.armed = True
    toggle.click()
    assert window.store.settings()["window_gestures"] and not window.controller.gesture.armed
    window.mode.setCurrentText("Media")
    window.refresh()
    assert window.page.window_controls.isHidden()
    window.mode.setCurrentText("Desktop")
    window.refresh()
    assert not window.page.window_controls.isHidden() and toggle.isChecked()
    toggle.click()
    assert not window.store.settings()["window_gestures"]


@pytest.mark.parametrize("action", ["Screenshot", "Lock computer"])
def test_confirmation_restores_minimized_aircontrol_and_cancel_discards_it(window, monkeypatch, action):
    calls = []
    monkeypatch.setattr(window.output, "action", calls.append)
    window.profile["bindings"]["Off-hand point"] = f"Action: {action}"
    window.controller.state_to(State.ACTIVE)
    window.showMinimized()
    window.controller.commands.request("Off-hand point", window.profile, 1)
    window.refresh()
    assert not window.isMinimized() and window.confirm_panel.isVisible()
    assert action in window.confirm_text.text()
    window.cancel_confirmation()
    window.controller.commands.confirm(2)
    window.controller.commands.step(2, 2)
    assert not calls and not window.confirm_panel.isVisible()
    window.hide()


@pytest.mark.parametrize(("mode", "gesture", "command"), [
    (mode, key, action.split(": ", 1)[1])
    for mode in ("Media", "Presentation", "Desktop")
    for key, action in default_profile(mode)["bindings"].items() if not key.startswith("Hands ")
])
def test_recorded_off_hand_commands_keep_their_default_bindings(mode, gesture, command):
    from scripts.verify_windows_workflows import Replay

    replay = Replay()
    profile = default_profile(mode)
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    for frame in range(36):
        now = 1 + frame / 30
        data = SimpleNamespace(timestamp=now, hands=replay.hands(gesture, now - 1))
        controller.tick(data, {**DEFAULTS, "window_gestures": True}, profile, now)
    assert controller.commands.count == 1 and output.events[-1] == ("action", command)
    assert controller.state == State.ACTIVE


def test_theme_overlay_and_keyboard_settings(window):
    window.set_setting("theme", "Light")
    window.set_setting("overlay", True)
    window.set_setting("overlay_landmarks", True)
    window.set_setting("opacity", 55)
    window.set_setting("overlay_position", "Bottom left")
    assert window.overlay.isVisible() and window.overlay_landmarks.isVisible()
    assert window.overlay_landmarks.theme == "Light"
    assert window.overlay.windowOpacity() == pytest.approx(.55, abs=.005)
    window.set_setting("overlay", False)
    assert not window.overlay.isVisible()
    window.set_setting("keyboard_size", 120)
    window.set_setting("keyboard_position", "Top center")
    window.toggle_keyboard()
    assert window.keyboard.isVisible()
    window.toggle_keyboard()
    assert not window.keyboard.isVisible()


def test_keyboard_buttons_and_modifiers(window, monkeypatch):
    events = []
    monkeypatch.setattr(window, "keyboard_target", lambda: True)
    monkeypatch.setattr(window.output, "type_character", lambda value: events.append(value))
    monkeypatch.setattr(window.output, "shortcut", lambda value: events.append(value))
    keyboard = window.keyboard
    keyboard.modifiers["SHIFT"].click()
    keyboard.letters["1"].click()
    keyboard.modifiers["CTRL"].click()
    keyboard.letters["a"].click()
    press(keyboard, "Backspace")
    press(keyboard, "Enter")
    assert events == ["!", "CTRL+A", "BACKSPACE", "ENTER"]
    assert not any(button.isChecked() for button in keyboard.modifiers.values())


def test_keyboard_dwell_needs_active_tracking_and_fires_once(window, monkeypatch):
    entered = []
    timestamp = [1.0]
    monkeypatch.setattr(window, "keyboard_target", lambda: True)
    monkeypatch.setattr(window.output, "type_character", entered.append)
    monkeypatch.setattr("aircontrol.keyboard.monotonic", lambda: timestamp[0])
    window.settings["dwell"] = 450
    window.toggle_keyboard()
    key = window.keyboard.letters["a"]
    cursor = key.mapToGlobal(key.rect().center())
    monkeypatch.setattr("aircontrol.keyboard.QCursor", SimpleNamespace(pos=lambda: cursor))
    window.keyboard.tick(False)
    assert not entered
    window.keyboard.tick(True)
    timestamp[0] = 1.3
    window.keyboard.tick(True)
    assert not entered
    timestamp[0] = 1.5
    window.keyboard.tick(True)
    timestamp[0] = 2.0
    window.keyboard.tick(True)
    assert entered == ["a"]
    window.toggle_keyboard()


def test_tray_close_keeps_app_open_and_stops_capture(window, monkeypatch):
    monkeypatch.setattr("aircontrol.app.QSystemTrayIcon", SimpleNamespace(isSystemTrayAvailable=lambda: True))
    stopped = Event()
    window.camera = SimpleNamespace(stop=stopped, close=stopped.set, workers=[])
    window.controller.state_to(State.STANDBY)
    window.set_setting("tray", True)
    window.show()
    window.close()
    assert stopped.is_set() and window.tray.isVisible() and not window.isVisible()
    window.set_setting("tray", False)


def test_startup_registers_only_the_packaged_executable(monkeypatch):
    from contextlib import nullcontext
    from aircontrol import windows

    saved = {}
    monkeypatch.setattr(windows.winreg, "CreateKey", lambda *args: nullcontext("test"))
    monkeypatch.setattr(windows.winreg, "SetValueEx", lambda key, name, reserved, kind, value: saved.update({name: value}))
    monkeypatch.setattr(windows.winreg, "DeleteValue", lambda key, name: saved.pop(name))
    monkeypatch.setattr(windows.sys, "frozen", True, raising=False)
    monkeypatch.setattr(windows.sys, "executable", r"C:\Test Folder\KAASHIFY-AirControl.exe")
    windows.set_startup(True)
    assert saved["KAASHIFY AirControl"] == r'"C:\Test Folder\KAASHIFY-AirControl.exe"'
    windows.set_startup(False)
    assert not saved


def test_automation_editor_and_windows_binding(window):
    window.navigate("Automation Studio")
    page = window.page
    macro_name = next(field for field in page.findChildren(QLineEdit) if field.placeholderText() == "Macro name")
    macro_name.setText("Quick action")
    saved, kind, action = page.findChildren(QComboBox)
    action.setCurrentText("Volume up")
    press(page, "Add step")
    kind.setCurrentText("Mouse")
    action.setCurrentText("Middle click")
    press(page, "Add step")
    press(page, "Up")
    press(page, "Save macro")
    macro = window.profile["macros"]["Quick action"]
    assert [step["value"] for step in macro["steps"]] == ["Middle click", "Volume up"]
    assert macro["confirm"]
    window.navigate("Windows Controls")
    trigger, command = window.page.findChildren(QComboBox)
    trigger.setCurrentText("Off-hand point")
    command.setCurrentText("Macro: Quick action")
    press(window.page, "Save binding")
    assert window.store.profiles()["Desktop"]["bindings"]["Off-hand point"] == "Macro: Quick action"


def test_foreground_profile_switching(window, monkeypatch):
    window.save_profile({**default_profile("Presentation"), "name": "Slide editor", "foreground": "slides.exe"})
    window.set_setting("auto_profiles", True)
    monkeypatch.setattr(window.output, "foreground_exe", lambda: "slides.exe")
    window.tick()
    assert window.profile["name"] == "Slide editor"
    monkeypatch.setattr(window.output, "foreground_exe", lambda: "notepad.exe")
    window.last_foreground = 0
    window.tick()
    assert window.profile["name"] == "Desktop"


@pytest.mark.parametrize("kind", ["Static", "Dynamic"])
def test_record_train_assign_and_save(window, monkeypatch, kind):
    stop = Event()
    window.camera = SimpleNamespace(stop=stop, close=stop.set, workers=[])
    monkeypatch.setattr(window, "start_camera", lambda: True)
    window.navigate("Gesture Studio")
    window.lesson.update(name=f"{kind} trial", kind=kind, target="Action: Volume up")
    for _ in range(3):
        window.start_capture(False)
        assert window.controller.state is State.TRAINING
        ready = Hand("Right", .99, hand_points("Point"))
        window.train_frame(None, ready, None, window.waiting + 2, True)
        start, end = (window.capture[key] for key in ("start", "end"))
        for index in range(16):
            points = tuple((x + index * .01, y, z) for x, y, z in hand_points("Point"))
            hand = Hand("Right", .99, points)
            window.train_frame(None, hand, None, start + (end - start) * index / 16, True)
        window.train_frame(None, None, None, end + .1, False)
    window.test_lesson()
    assert "3/3" in window.lesson_message
    window.save_lesson()
    profile = window.store.profiles()["Desktop"]
    assert len(profile["models"][f"{kind} trial"]["examples"]) == 3
    assert profile["bindings"][f"Custom: {kind} trial"] == "Action: Volume up"


def test_calibration_fits_range_and_can_restore_default(window, monkeypatch):
    monkeypatch.setattr(window, "start_camera", lambda: True)
    window.start_calibration()
    assert window.controller.state is State.TRAINING
    window.train_frame(None, Pose("Point"), None, window.waiting + 3, True)
    deadline, points = window.calibration
    for index in range(20):
        point = (.25 + .024 * index, .20 + .026 * index, 0)
        window.train_frame(None, Pose("Point", points=(point,) * 21), None, deadline - 1, True)
    assert len(points) == 21
    window.train_frame(None, None, None, deadline + .01, False)
    assert window.settings["bounds"] != DEFAULTS["bounds"]
    window.reset_calibration()
    assert window.settings["bounds"] == DEFAULTS["bounds"]


@pytest.mark.parametrize(("pose", "button"), [
    ("Pinch middle", "right"), ("Pinch ring", "middle"), ("Pinch pinky", "double"),
])
def test_secondary_clicks_confirm_and_fire_once(pose, button):
    gesture = GestureEngine()
    arm(gesture)
    results = []
    for time in (1.22, 1.27, 1.33, 1.42, 1.5):
        results.extend(gesture.update(Pose(pose), None, time, DEFAULTS, (.5, .5)))
    assert results == [Intent("click", button)]


@pytest.mark.parametrize(("target", "axis"), [((.70, .45), "h"), ((.50, .27), "v")])
def test_two_finger_scroll_in_both_axes(target, axis):
    gesture = GestureEngine()
    arm(gesture)
    initial = Pose("Peace", center=(.5, .45))
    gesture.update(initial, None, 1.22, DEFAULTS, (.5, .5))
    gesture.update(initial, None, 1.34, DEFAULTS, (.5, .5))
    events = gesture.update(Pose("Peace", center=target), None, 1.43, DEFAULTS, (.5, .5))
    assert len(events) == 1 and events[0].kind == "scroll" and events[0].value[0] == axis


@pytest.mark.parametrize("action", ACTION_KEYS)
def test_windows_chord_actions_route_to_supported_keys(action):
    output = Windows.__new__(Windows)
    captured = []
    output.foreground = lambda: None
    output.shortcut = lambda chord: captured.append(keycodes(chord))
    output.action(action)
    assert captured == [keycodes(ACTION_KEYS[action])]


@pytest.mark.parametrize(("still_showing", "expected"), [(True, ["ESC", "ESC"]), (False, ["ESC"])])
def test_end_presentation_turns_laser_off_then_exits_only_its_slide_show(monkeypatch, still_showing, expected):
    output = Windows.__new__(Windows)
    output.foreground = lambda: 11
    output.release = lambda: True
    output._window_owner = lambda h: (1, 2)
    output.foreground_exe = lambda: "powerpnt.exe"

    def window_class(handle, buffer, length):
        buffer.value = "screenClass"
        return len(buffer.value)

    output.window_class = window_class
    keys = []
    output.shortcut = keys.append
    commands = Commands(output)
    commands.request("Off-hand fist", default_profile("Presentation"), 1)
    commands.step(1, 1)
    assert keys == ["ESC"]
    output.foreground = lambda: 11 if still_showing else 22
    commands.step(1.16, 1.16)
    assert keys == expected


def test_sensitive_system_actions_use_typed_native_methods():
    output = Windows.__new__(Windows)
    events = []
    output.user = SimpleNamespace(LockWorkStation=lambda: events.append("lock") or True)
    output._window_action = events.append
    output._brightness = lambda amount: events.append(amount)
    for action in ACTIONS[len(ACTION_KEYS):]:
        output.action(action)
    assert events == ["Minimize window", "lock", 10, -10]


def test_dominant_hand_swap_and_single_hand_mode():
    controller = Controller(None)
    left = Pose("Point", side="Left")
    right = Pose("Palm", side="Right")
    snapshot = SimpleNamespace(hands=(left, right))
    assert controller.select_hands(snapshot, DEFAULTS) == (right, left)
    assert controller.select_hands(snapshot, {**DEFAULTS, "dominant": "Left"}) == (left, right)
    assert controller.select_hands(snapshot, {**DEFAULTS, "two_hands": False}) == (right, None)


def test_recorded_point_scroll_fist_open_palm_and_thumbs_up():
    recorded = json.loads(Path(__file__).with_name("recorded_poses.json").read_text(encoding="utf-8"))
    for case in recorded:
        for points in case["hands"]:
            hand = Hand(**points)
            assert hand.pose() == case["expected"], case["asset"]
            assert hand.pose("Pinch middle") == case["expected"], case["asset"]


def test_recorded_point_produces_pointer_movement_without_a_click():
    recorded = json.loads(Path(__file__).with_name("recorded_poses.json").read_text(encoding="utf-8"))
    pointing = next(case for case in recorded if case["expected"] == "Point")
    hand = Hand(**pointing["hands"][0])
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    for stamp in (1, 1.17, 1.22, 1.31):
        controller.tick(SimpleNamespace(timestamp=stamp, hands=(hand,)), DEFAULTS, default_profile("Desktop"), stamp)
    assert any(isinstance(event, tuple) and event[0] == "move" for event in output.events)
    assert not any(isinstance(event, tuple) and event[0] in ("click", "hold") for event in output.events)


@pytest.mark.parametrize(("gesture", "right_target", "left_target"), [
    ("Hands together", (.56, .58), (.44, .58)),
    ("Hands left", (.46, .58), (.16, .58)),
    ("Hands right", (.84, .58), (.54, .58)),
    ("Hands up", (.65, .34), (.35, .34)),
])
def test_two_hand_window_and_zoom_intents(gesture, right_target, left_target):
    engine = GestureEngine()
    arm(engine)
    engine.update(Pose("Palm", center=(.65, .58)), Pose("Palm", side="Left", center=(.35, .58)),
                  1.22, DEFAULTS, (.5, .5))
    events = engine.update(Pose("Palm", center=right_target), Pose("Palm", side="Left", center=left_target),
                           1.34, DEFAULTS, (.5, .5))
    assert events == [Intent("shortcut", gesture)]


def test_gaming_profile_does_not_move_pointer_until_enabled():
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile("Gaming")
    for stamp in (1, 1.16, 1.20):
        controller.tick(snapshot(stamp), DEFAULTS, profile, stamp)
    assert not any(isinstance(event, tuple) for event in output.events)
    controller.tick(snapshot(1.23), {**DEFAULTS, "gaming_pointer": True}, profile, 1.23)
    assert output.events[-1][0] == "move"


def test_approved_application_and_website_steps_reach_their_own_handlers(monkeypatch):
    output = Output()
    output.launch = lambda value: output.events.append(("application", value))
    monkeypatch.setattr("aircontrol.control.os.startfile", lambda value: output.events.append(("website", value)))
    profile = default_profile("Custom")
    profile["macros"]["Open resources"] = {"confirm": False, "steps": [
        {"kind": "Application", "value": r"C:\Tools\Sample.exe"},
        {"kind": "Website", "value": "https://example.com"},
    ]}
    profile["bindings"]["Off-hand pinch"] = "Macro: Open resources"
    commands = Commands(output)
    commands.request("Off-hand pinch", validate_profile(profile), 1)
    assert commands.pending and not commands.steps
    commands.confirm(2)
    commands.step(2, 2)
    commands.step(2.1, 2.1)
    assert ("application", r"C:\Tools\Sample.exe") in output.events
    assert ("website", "https://example.com") in output.events
