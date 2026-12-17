"""Regression coverage for the 1.1.0 audit. No desktop commands or camera access."""
from types import SimpleNamespace
from threading import Event
from time import perf_counter

import numpy as np
import pytest
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QListWidget

from aircontrol.app import MainWindow
from aircontrol.control import Commands, Controller, State, effective_bounds
from aircontrol.gestures import Hand, Intent
from aircontrol.profiles import DEFAULTS, Store, default_profile, validate_profile, without_samples
from aircontrol.training import features, prepare
from aircontrol.vision import Snapshot
from test_control import Output, desktop, resizable, snapshot
from test_feature_workflows import qt, window, press
from test_gestures import Pose, hand_points


def hand(pose, side="Right"):
    return Hand(side, .99, hand_points(pose))


def model(pose):
    h = hand(pose)
    sample = prepare([features(h, h.center)], "Static")
    return dict(kind="Static", threshold=.987, examples=[sample]*3, negatives=[])


def macro(steps):
    p = default_profile("Custom")
    p["macros"]["Demo"] = {"confirm": True, "steps": steps}
    p["bindings"]["Swipe up"] = "Macro: Demo"
    return validate_profile(p)


def replay(controller, profile, hands, stamp, **options):
    frame = SimpleNamespace(timestamp=stamp, hands=hands)
    controller.tick(frame, {**DEFAULTS, **options}, profile, stamp)


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_held_fist_only_one_command_per_hold(fps):
    profile = default_profile("Media")
    profile["models"]["Clench"] = model("Fist")
    profile["bindings"]["Custom: Clench"] = "Action: Next track"
    output = Output()
    ctrl = Controller(output)
    ctrl.state_to(State.ACTIVE)
    for i in range(fps*4):
        other = hand("Point" if 1.6 <= i/fps < 2.2 else "Fist", "Left")
        replay(ctrl, profile, (hand("Palm"), other), 1+i/fps)
    assert [e for e in output.events if e[0] == "action"] == [("action", "Mute")]*2


@pytest.mark.parametrize("kind,value", [("Shortcut", "CTRL+F"), ("Mouse", "Left click"), ("Action", "Task View")])
@pytest.mark.parametrize("switch", ["window", "owner"])
def test_delayed_input_cancels_on_focus_or_owner_change(kind, value, switch):
    o = Output()
    o._window_owner = lambda handle: (1, 2)
    c = Commands(o)
    c.request("Swipe up", macro([dict(kind=kind, value=value, delay=500)]), 1)
    c.confirm(2)
    if switch == "window":
        o.target += 1
    else:
        o._window_owner = lambda handle: (1, 3)
    c.step(2.51, 2.5)
    assert not c.steps and "changed" in c.message and not c.count
    assert all(e == "release" for e in o.events)


@pytest.mark.parametrize("stop", ["stop", "loss", "focus"])
@pytest.mark.parametrize("kind", ["double", "powerpoint"])
def test_no_follow_up_input_after_interrupt(kind, stop):
    o = Output()
    ctrl = Controller(o)
    ctrl.state_to(State.ACTIVE)
    p = default_profile("Presentation")
    ctrl.profile_name = p["name"]
    c = ctrl.commands
    now = perf_counter()
    if kind == "double":
        c.pointer(Intent("click", "double"), now)
    else:
        def exit_show(value):
            o.shortcut("ESC")
            return "second escape"
        o.action = exit_show
        c.request("Off-hand fist", p, now)
        c.step(now, now)
    assert c.steps
    if stop == "stop":
        ctrl.state_to(State.STANDBY)
    if stop == "focus":
        o.target += 1
    ctrl.tick(None if stop == "loss" else snapshot(now+.2), DEFAULTS, p, now+.2)
    assert not c.steps and len([e for e in o.events if e != "release"]) == 1


def test_display_worker_can_be_canceled():
    o = Output()
    started = Event()
    def slow(value, handle, stop):
        started.set()
        if not stop.wait(1):
            o.events.append("unexpected")
    o._brightness = slow
    c = Commands(o)
    c.action("Brightness up", 1)
    assert started.wait(.5)
    c.clear()
    c.brightness.join(.5)
    assert not c.brightness.is_alive() and "unexpected" not in o.events


def test_pointer_telemetry_counts_calls_only():
    o = Output()
    c = Controller(o)
    c.state_to(State.ACTIVE)
    for i in range(47):
        replay(c, default_profile("Desktop"), (hand("Point"),), 1+i/30)
    assert c.commands.count == len([v for v in o.events if v[0] == "move"]) == 1
    c.state_to(State.STANDBY)
    assert c.commands.latency is None and not c.commands.timings


def test_profile_recovery_and_validation(tmp_path):
    store = Store(tmp_path/"test.db")
    store.db.execute("UPDATE profiles SET data='broken' WHERE name='Media'")
    store.db.execute("INSERT INTO settings VALUES ('bounds','[0,0,0,0]')")
    assert store.settings()["bounds"] == DEFAULTS["bounds"]
    assert not store.profiles()["Media"]["enabled"]
    assert store.profiles()["Desktop"]["enabled"]
    assert store.db.execute("SELECT COUNT(*) FROM recovery").fetchone()[0] == 2
    store.db.close()


def test_calibration_is_per_profile_and_camera(window):
    window.select_mode("Accessibility")
    assert effective_bounds(window.settings, window.profile)[0] == .23
    bounds = [.3, .24, .65, .67]
    window.set_setting("bounds", bounds)
    window.set_setting("camera", 1)
    assert window.settings["bounds"] != bounds
    window.set_setting("camera", 0)
    assert effective_bounds(window.settings, window.profile) == bounds
    window.select_mode("Media")
    assert window.settings["bounds"] != bounds
    window.select_mode("Accessibility")
    assert window.settings["bounds"] == bounds


def test_wait_for_first_hand_and_personal_pinch(window, monkeypatch):
    monkeypatch.setattr(window, "start_camera", lambda: True)
    window.start_calibration(True)
    t = window.waiting
    window.train_frame(None, None, None, t+5, False)
    assert window.waiting == t
    for i in range(30):
        window.train_frame(None, hand("Pinch index"), None, t+6+i/30, True)
    window.train_frame(None, None, None, t+9, False)
    assert .15 <= window.settings["pinch_ratio"] < .27
    window.start_capture(False)
    window.train_frame(None, None, None, window.waiting+13, False)
    assert not window.capture and "retry" in window.notice


def test_sequence_roundtrip_and_order(window):
    p = default_profile("Custom")
    p["models"] = {"Open": model("Palm"), "Close": model("Fist")}
    p["sequences"] = {"Toggle": ["Open", "Close"]}
    p["bindings"]["Sequence: Toggle"] = "Action: Mute"
    p = window.store.save(p)
    assert window.store.profiles()["Custom"]["sequences"] == p["sequences"]
    assert not validate_profile(without_samples(p))["bindings"]
    o = Output()
    c = Controller(o)
    c.state_to(State.ACTIVE)
    for i in range(75):
        pose = "Palm" if i < 22 else "Point" if i < 38 else "Fist"
        replay(c, p, (hand(pose),), 1+i/30)
    assert o.events.count(("action", "Mute")) == 1
    p["bindings"]["Custom: Open"] = "Action: Volume down"
    with pytest.raises(ValueError):
        validate_profile(p)


def test_practice_blocks_input_and_macros(window, monkeypatch):
    def blocked(*args):
        pytest.fail("Practice reached a real desktop command")
    for method in ("action", "move", "click", "shortcut", "launch", "type_character", "hold"):
        monkeypatch.setattr(window.output, method, blocked)
    monkeypatch.setattr("aircontrol.control.os.startfile", blocked)
    window.controller.state_to(State.ACTIVE)
    window.navigate("Practice")
    ctrl = window.page.simulator
    assert window.controller.state != State.ACTIVE and not window.active_button.isEnabled()
    for i in range(60):
        pose = "Pinch index" if 15 < i < 38 else "Point"
        replay(ctrl, default_profile("Desktop"), (hand(pose),), 1+i/30)
    p = macro([dict(kind="Website", value="https://example.org"), dict(kind="Shortcut", value="CTRL+F")])
    ctrl.commands.request("Swipe up", p, 4)
    assert "Would run" in window.page.practice_board.message
    assert not ctrl.commands.steps and not ctrl.commands.pending
    window.navigate("Dashboard")
    assert window.controller.state != State.ACTIVE


def test_practice_target_and_window(window):
    window.navigate("Practice")
    board = window.page.practice_board
    board.move(board.target)
    board.click("left")
    assert "hit" in board.message
    board.hold("left")
    board.move(board.center)
    board.release()
    assert board.message == "Drop complete!"
    board.action("Grab window")
    board.action("Move window left")
    assert board.center[0] == .25
    board.action("Undo window")
    assert board.center[0] == .72


def test_native_placement_resize_snap_undo(resizable):
    resizable.is_minimized = lambda h: False
    assert resizable.action("Grab window")
    assert resizable.arrange(.5, .5, 1.5)
    rect = resizable.placement.normal
    assert rect.right - rect.left == 1008
    assert resizable.arrange(.01, .9, 1., "Quarters")
    r = resizable.placement.normal
    assert (r.left, r.top, r.right, r.bottom) == (0, 500, 960, 1000)
    assert resizable.action("Undo window")
    assert resizable.placement.normal.left == 50
    assert not resizable.action("Undo window")


def test_keyboard_hide_draft_and_binding(window):
    window.toggle_keyboard()
    window.keyboard.modifiers["CTRL"].click()
    press(window.keyboard, "Hide")
    assert not window.keyboard.modifiers["CTRL"].isChecked()
    window.navigate("Automation Studio")
    press(window.page, "Add step")
    window.navigate("Windows Controls")
    window.page.findChild(QListWidget).setCurrentRow(1)
    assert window.page.findChildren(QComboBox)[0].currentText() == "Swipe right"
    window.navigate("Automation Studio")
    assert window.page.findChild(QListWidget).count() == 1


def test_loaded_model_selection_and_sample_delete(window):
    window.lesson.update(model("Palm"), name="Open")
    window.save_lesson()
    assert window.page.findChild(QComboBox).currentText() == "Open"
    assert window.page.findChild(QDoubleSpinBox).value() == .987
    press(window.page, "Remove sample")
    assert len(window.lesson["examples"]) == 2
    assert len(window.store.profiles()["Desktop"]["models"]["Open"]["examples"]) == 3


def test_startup_mode(qt, tmp_path):
    w = MainWindow(tmp_path)
    w.create_profile("Slides", "Presentation")
    w.cleanup()
    w2 = MainWindow(tmp_path)
    try:
        assert w2.mode.currentText() == w2.profile["mode"] == "Presentation"
    finally:
        w2.cleanup()


def test_auto_switch_freezes_for_confirmation(window, monkeypatch):
    window.settings["auto_profiles"] = True
    window.profiles["Media"]["foreground"] = "player.exe"
    monkeypatch.setattr(window.output, "foreground_exe", lambda: "player.exe")
    window.navigate("Gesture Library")
    window.tick()
    assert window.profile["name"] == "Media"
    from PySide6.QtWidgets import QLabel
    assert "Media bindings" in [l.text() for l in window.page.findChildren(QLabel)]
    window.controller.commands = Commands(Output())
    c = window.controller.commands
    c.request("Swipe up", macro([dict(kind="Shortcut", value="CTRL+F", delay=500)]), perf_counter())
    monkeypatch.setattr(window.output, "foreground_exe", lambda: "aircontrol.exe")
    window.last_foreground = 0
    window.tick()
    window.refresh()
    assert c.pending and window.profile["name"] == "Media"
    assert "500 ms" in window.confirm_text.text() and "notepad.exe" in window.confirm_text.text()


@pytest.mark.parametrize("interrupt", ["stop", "closed", "lost", "none"])
def test_throw_previews_before_committing(window, interrupt):
    window.navigate("Practice")
    ctrl, board = window.page.simulator, window.page.practice_board
    p = default_profile("Desktop")
    def frame(i, pose, x):
        replay(ctrl, p, (Pose(pose, center=(x,.5)),), 1+i/30, window_gestures=True, advanced_windows=True)
    for i in range(25):
        frame(i, "Palm" if i < 8 else "Fist", .5)
    assert board.grabbed
    for i, x in enumerate([.55, .59, .62, .66, .68], 25):
        frame(i, "Fist" if i < 27 else "Palm", x)
    assert ctrl.preview and board.grabbed
    if interrupt == "stop":
        ctrl.state_to(State.STANDBY)
    if interrupt == "lost":
        ctrl.tick(None, DEFAULTS, p, 2)
    for i in range(30, 51):
        frame(i, "Fist" if interrupt == "closed" else "Palm", .68)
    assert not ctrl.preview
    assert bool(board.grabbed) == (interrupt != "none")


def test_undo_minimized_or_reassigned_window_is_blocked(resizable):
    resizable.action("Grab window")
    resizable.arrange(0., .2, 1., "Halves")
    resizable.is_minimized = lambda h: True
    assert not resizable.action("Undo window")
    assert resizable.undo is None


def test_camera_tick_ingests_synthetic_frames_in_practice(window, monkeypatch):
    window.navigate("Practice")
    stop = Event()
    window.camera = SimpleNamespace(stop=stop, close=stop.set, workers=[], snapshot=None, error="")
    window.controller.state_to(State.STANDBY)
    start = perf_counter()
    for i in range(90):
        t = start+i/30
        monkeypatch.setattr("aircontrol.app.monotonic", lambda: t)
        window.camera.snapshot = Snapshot(t, np.zeros((100, 160, 3), dtype=np.uint8),
                                          (hand("Point"),), 30, 30, 10, 11, 0)
        window.tick()
    assert "front lighting" in window.page.guidance.text()
    assert window.page.simulator.commands.count == 1
    assert window.controller.commands.count == 0
    window.toggle_active()
    assert window.controller.state == State.STANDBY
    window.navigate("Dashboard")
    assert window.controller.state == State.STANDBY


def test_drag_and_dwell_guardrails(window):
    window.set_setting("drag_ms", 250)
    window.set_setting("confirm_ms", 400)
    assert window.settings["drag_ms"] >= 500
    window.set_setting("dwell", 100)
    assert window.settings["dwell"] == 350


def test_live_feedback_keeps_click_visible_and_shares_dashboard_switch(window):
    from PySide6.QtWidgets import QCheckBox
    window.navigate("Live Tracking")
    switch = window.page.window_controls.findChild(QCheckBox)
    assert not switch.isChecked()
    switch.click()
    assert window.settings["window_gestures"]
    output = Output()
    ctrl = window.controller
    ctrl.commands = Commands(output)
    ctrl.state_to(State.ACTIVE)
    profile = default_profile("Desktop")
    for i in range(30):
        lead = hand("Pinch index" if 12 <= i < 15 else "Point")
        replay(ctrl, profile, (lead,), 1+i/30)
    assert output.events.count(("click", "left")) == 1
    assert ctrl.commands.last == "Pointer"
    window.refresh(None, lead)
    assert window.page.metrics["Last action"].text() == "Left click"
    window.navigate("Dashboard")
    assert window.page.window_controls.findChild(QCheckBox).isChecked()


def test_long_confirmation_both_themes(window, qt):
    window.controller.commands = Commands(Output())
    p = macro([dict(kind="Shortcut", value="CTRL+F", delay=500)]*16)
    window.controller.commands.request("Swipe up", p, perf_counter())
    for theme in ("Light", "Dark"):
        window.set_setting("theme", theme)
        qt.processEvents()
        assert window.confirm_text.text().count("CTRL+F") == 16
        assert window.confirm_text.objectName() == "Approval"
    window.cancel_confirmation()


def test_bad_sequence_rejected():
    p = default_profile("Custom")
    p["sequences"] = {"X": ["unknown", "missing"]}
    with pytest.raises(ValueError):
        validate_profile(p)
