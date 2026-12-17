import ctypes as c
from types import SimpleNamespace

import pytest

from aircontrol.control import Commands, Controller, State
from aircontrol.profiles import DEFAULTS, default_profile, validate_profile
from aircontrol.windows import Input, Placement, Windows, keycodes, normalized_axis, w
from test_gestures import Pose


class Output:
    def __init__(self):
        self.events = []
        self.target = 12
        self.exe = "notepad.exe"
        self.holding = False

    def release(self):
        self.holding = False
        self.events.append("release")
        return True

    def position(self):
        return .5, .5

    def foreground(self):
        return self.target

    def is_window(self, target):
        return target != 0

    def focus(self, target):
        self.events.append(("focus", target))
        self.target = target
        return True

    def foreground_exe(self):
        return self.exe

    def shortcut(self, chord):
        self.events.append(("shortcut", chord))

    def action(self, value):
        self.events.append(("action", value))

    def click(self, value):
        self.events.append(("click", value))

    def move(self, value):
        self.events.append(("move", value))

    def hold(self, value):
        self.holding = True
        self.events.append(("hold", value))


def snapshot(stamp, pose="Point", confidence=.98):
    return SimpleNamespace(timestamp=stamp, hands=(Pose(pose, confidence=confidence),))


@pytest.mark.parametrize("mode,action", [("Presentation", "Next slide"), ("Media", "Next track")])
def test_swipe_with_open_dominant_hand_in_profiles_without_pair_bindings(mode, action):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile(mode)
    for i in range(25):
        stamp = 1 + i/30
        other = Pose("Palm", side="Left", center=(.25 + max(0, i-12)*.02, .45))
        frame = SimpleNamespace(timestamp=stamp, hands=(Pose("Palm"), other))
        controller.tick(frame, DEFAULTS, profile, stamp)
    assert output.events.count(("action", action)) == 1


@pytest.mark.parametrize("fps", [15, 30, 60])
@pytest.mark.parametrize("speed", [.04, .28])
@pytest.mark.parametrize("drag", [False, True])
def test_smooth_motion_at_camera_rates(fps, speed, drag):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile("Desktop")
    moves = []
    for tick in range(126):
        now = tick * .016
        stamp = int(now * fps) / fps
        frame = snapshot(1 + stamp, "Pinch index" if drag and stamp >= .3 else "Point")
        frame.hands[0].points = ((.22 + stamp * speed, .5, 0),) * 21
        previous = len(output.events)
        controller.tick(frame, DEFAULTS, profile, 1 + now)
        if now > 1:
            moves.extend(value[0] for kind, value in output.events[previous:] if kind == "move")
    assert len(moves) >= 60
    assert all(0 < b - a < speed * .04 for a, b in zip(moves, moves[1:]))
    assert moves[-1] <= (.22 + 2 * speed - .16) / .68
    assert output.events.count(("hold", "left")) == int(drag)
    assert not any(event[0] == "click" for event in output.events)


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_filtered_jitter_and_single_click_at_camera_rates(fps):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile("Desktop")
    samples = []
    for tick in range(125):
        now = tick * .016
        index = int(now * fps)
        stamp = index / fps
        frame = snapshot(1 + stamp, "Pinch index" if 1.4 <= stamp < 1.68 else "Point")
        frame.hands[0].points = ((.5 + .004 * (-1) ** index, .5, 0),) * 21
        before = len(output.events)
        controller.tick(frame, DEFAULTS, profile, 1 + now)
        if .8 < now < 1.4:
            samples.extend(event[1][0] for event in output.events[before:] if event[0] == "move")
    assert max(samples) - min(samples) < .004
    assert output.events.count(("click", "left")) == 1
    assert ("hold", "left") not in output.events


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_one_neutral_frame_keeps_pointer_continuity(fps):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile("Desktop")
    for tick in range(95):
        t = tick * .016
        index = int(t * fps)
        frame = snapshot(1 + index / fps, "Neutral" if index == fps else "Point")
        frame.hands[0].points = ((.3 + .2 * index / fps, .5, 0),) * 21
        controller.tick(frame, DEFAULTS, profile, 1 + t)
        if index == fps + 1:
            assert controller.gesture.last_point == frame.timestamp
    moves = [event[1][0] for event in output.events if event[0] == "move"]
    assert max(b - a for a, b in zip(moves, moves[1:])) < .015


@pytest.mark.parametrize("stop", ["lost", "paused", "stale", "pinch", "macro"])
def test_stop_cancels_interpolation(stop):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile("Desktop")
    for i in range(11):
        stamp = 1 + i / 30
        frame = snapshot(stamp)
        frame.hands[0].points = ((.3 + i * .02, .5, 0),) * 21
        controller.tick(frame, DEFAULTS, profile, stamp)
        if i < 10:
            controller.tick(frame, DEFAULTS, profile, stamp + .016)
    assert controller.motion.current != controller.motion.target
    if stop == "paused":
        controller.state_to(State.STANDBY)
    if stop == "macro":
        controller.commands.steps = ({"kind": "Shortcut"},)
        controller.commands.due = stamp + 1
    if stop == "lost":
        frame = None
    if stop == "pinch":
        frame = snapshot(stamp + .032, "Pinch index")
    output.events.clear()
    controller.tick(frame, DEFAULTS, profile, stamp + (.31 if stop == "stale" else .032))
    assert controller.motion is None
    assert not any(event[0] == "move" for event in output.events)


@pytest.mark.parametrize("loss", ["missing", "stale", "low confidence", "emergency", "disabled"])
def test_stop_releases_drags_and_cancels_pending_steps(loss):
    output = Output()
    controller = Controller(output)
    profile = default_profile("Desktop")
    controller.state_to(State.ACTIVE)
    for stamp in (1, 1.17, 1.23, 1.35, 1.51, 1.65, 1.73):
        controller.tick(snapshot(stamp, "Point" if stamp <= 1.17 else "Pinch index"),
                        DEFAULTS, profile, stamp)
    assert output.holding
    controller.commands.steps = ({"delay": 1000},)
    if loss == "missing":
        controller.tick(None, DEFAULTS, profile, 1.8)
    elif loss == "stale":
        controller.tick(snapshot(1.3), DEFAULTS, profile, 1.8)
    elif loss == "low confidence":
        controller.tick(snapshot(1.8, confidence=.2), DEFAULTS, profile, 1.8)
    elif loss == "emergency":
        controller.state_to(State.STANDBY, "Emergency stop")
    else:
        controller.state_to(State.DISABLED, "Camera disconnected")
    assert not output.holding and not controller.commands.steps and not controller.gesture.armed


@pytest.mark.parametrize("state", [State.DISABLED, State.STANDBY, State.TRAINING])
def test_inactive_states_block_input(state):
    output = Output()
    controller = Controller(output)
    controller.state_to(state)
    output.events.clear()
    for stamp in (1, 1.17, 1.2, 1.36):
        controller.tick(snapshot(stamp), DEFAULTS, default_profile("Desktop"), stamp)
    assert output.events == []


def test_macro_delays_conditions_and_confirmation():
    windows = Output()
    commands = Commands(windows)
    profile = default_profile("Custom")
    profile["bindings"]["Off-hand pinch"] = "Macro: Focus tools"
    profile["macros"]["Focus tools"] = {"confirm": True, "steps": [
        {"kind": "Shortcut", "value": "CTRL+F", "delay": 250, "foreground": "notepad.exe"},
        {"kind": "Action", "value": "Mute", "delay": 500, "foreground": "other.exe"},
    ]}
    profile = validate_profile(profile)
    commands.request("Off-hand pinch", profile, 1)
    commands.step(1.9, 1.9)
    assert not any(isinstance(value, tuple) for value in windows.events)
    windows.target = 23
    commands.confirm(2)
    assert windows.target == 12
    commands.step(2.20, 2.19)
    assert ("shortcut", "CTRL+F") not in windows.events
    commands.step(2.25, 2.24)
    assert ("shortcut", "CTRL+F") in windows.events
    commands.step(2.76, 2.75)
    assert "Skipped" in commands.last and ("action", "Mute") not in windows.events


def test_lock_always_requires_confirmation_that_expires():
    output = Output()
    commands = Commands(output)
    profile = default_profile("Custom")
    profile["bindings"]["Off-hand pinch"] = "Action: Lock computer"
    commands.request("Off-hand pinch", profile, 1)
    assert commands.pending
    commands.confirm(22)
    commands.step(23, 23)
    assert not commands.steps and ("action", "Lock computer") not in output.events


def test_confirmed_mouse_macro_restores_its_pointer_position():
    output = Output()
    commands = Commands(output)
    profile = default_profile("Custom")
    profile["bindings"]["Off-hand pinch"] = "Macro: Select"
    profile["macros"]["Select"] = {
        "confirm": True, "steps": [{"kind": "Mouse", "value": "Left click"}],
    }
    commands.request("Off-hand pinch", validate_profile(profile), 1)
    output.target = 15
    commands.confirm(2)
    commands.step(2.1, 2.08)
    assert ("focus", 12) in output.events
    assert output.events.index(("move", (.5, .5))) < output.events.index(("click", "left"))


def test_keyboard_order_release_and_pointer_native_flags():
    windows = Windows.__new__(Windows)
    windows.keys, windows.buttons = {}, set()
    emitted = []
    windows._input = lambda payload, kind: emitted.append(
        (kind, payload.key.vk, payload.key.scan, payload.key.flags) if kind else
        (kind, payload.mouse.x, payload.mouse.y, payload.mouse.flags)
    )
    windows.key_state = lambda vk: 0
    windows.display = "All displays"
    assert c.sizeof(Input) == 40
    assert keycodes("Ctrl+Shift+A") == (17, 16, 65)
    windows.shortcut("Ctrl+A")
    assert emitted == [(1, 17, 0, 0), (1, 65, 0, 0), (1, 65, 0, 2), (1, 17, 0, 2)]
    windows.type_character("!")
    assert emitted[-2:] == [(1, 0, 33, 4), (1, 0, 33, 6)]
    windows.move((.5, 1.0))
    assert emitted[-1] == (0, 32768, 65535, 0xC001)
    windows.hold("left")
    assert windows.release()
    assert emitted[-1] == (0, 0, 0, 4)


def test_windows_leaves_physical_modifiers_held_and_recovers_a_failed_release():
    windows = Windows.__new__(Windows)
    windows.keys, windows.buttons = {}, set()
    windows.key_state = lambda vk: 0x8000 if vk == 17 else 0
    events = []

    def inject(vk, scan, flags):
        events.append((vk, flags))
        if len(events) == 2:
            raise OSError("temporarily blocked")

    windows._key = inject
    with pytest.raises(OSError):
        windows.shortcut("CTRL+A")
    assert windows.release()
    assert events == [(65, 0), (65, 2), (65, 2)]


def test_left_monitor_negative_coordinates_and_mixed_dpi_math():
    windows = Windows.__new__(Windows)
    windows.display = "DISPLAY2"
    windows.displays = lambda: {"DISPLAY2": (-1280, 40, 1280, 1024)}
    windows.virtual_bounds = lambda: (-1280, 0, 3200, 1440)
    calls = []
    windows._mouse = lambda *args: calls.append(args)
    windows.move((1, 0))
    assert calls == [(0xC001, round(1279 / 3199 * 65535), round(40 / 1439 * 65535))]
    assert normalized_axis(-1280, -1280, 3200) == 0
    assert normalized_axis(1919, -1280, 3200) == 1


@pytest.mark.parametrize("mode,enabled,toggle,active", [
    ("Desktop", True, True, True), ("Desktop", False, True, False), ("Desktop", True, False, False),
    ("Presentation", True, True, False), ("Media", True, True, False), ("Gaming", True, True, False),
    ("Accessibility", True, True, False), ("Custom", True, True, False),
])
def test_window_gestures_follow_active_profile_and_dominant_hand(mode, enabled, toggle, active):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    settings = {**DEFAULTS, "window_gestures": toggle, "dominant": "Left"}
    profile = {**default_profile(mode), "enabled": enabled}
    for index in range(40):
        time = 1 + index * .05
        pose = "Palm" if index < 15 else "Fist"
        x = .4 + min(.25, max(0, (index - 7) * .05))
        hand = Pose(pose, side="Left", center=(x, .4))
        controller.tick(SimpleNamespace(timestamp=time, hands=(hand,)), settings, profile, time)
    assert controller.state == State.ACTIVE
    events = [event for event in output.events if event != "release"]
    expected = [("action", "Move window right"), ("action", "Grab window")]
    assert events == (expected if active else [])


@pytest.fixture
def desktop():
    output = Windows.__new__(Windows)
    output.grabbed = None
    output.last_minimized = None
    output._window_owner = lambda handle: (42, 1234)
    output.is_window = output.is_minimized = lambda handle: True
    output.post_message = lambda *args: output.events.append(args) or True
    output.focus = lambda handle: output.events.append(("focus", handle))
    output.foreground = lambda: 123
    output.window_class = lambda *args: 1
    output.monitor_from_window = lambda handle, flags: 1
    output._monitors = lambda: {1: ("Primary", (0, 0, 1920, 1080)), 2: ("Left", (-1280, 50, 1280, 1024))}
    output.key_state = lambda vk: 0
    output.events = []
    output.shortcut = output.events.append
    output.show_window = lambda handle, command: output.events.append((handle, command)) or True
    return output


@pytest.fixture
def resizable(desktop):
    desktop.style = lambda handle, field: 0x50000 if field == -16 else 0
    desktop._workspace = lambda monitor: {1: (0, 0, 1920, 1000), 2: (-1280, 50, 1280, 980)}[monitor]
    desktop.placement = Placement(length=c.sizeof(Placement), show=1, normal=w.RECT(50, 100, 1150, 800))

    def read(handle, ptr):
        c.memmove(ptr, c.byref(desktop.placement), c.sizeof(Placement))
        return True

    def write(handle, ptr):
        c.memmove(c.byref(desktop.placement), ptr, c.sizeof(Placement))
        desktop.events.append((handle, desktop.placement.show))
        return True

    desktop.get_placement, desktop.set_placement = read, write
    return desktop


def test_grab_preserves_original_on_edge_and_throws_same_app_after_focus_change(resizable):
    assert resizable.action("Grab window")
    rect = resizable.placement.normal
    assert (rect.right - rect.left, rect.bottom - rect.top) == (672, 350)
    assert not resizable.action("Grab window")
    resizable.foreground = lambda: 555
    assert not resizable.action("Move window right")
    assert resizable.action("Move window left")
    assert resizable.events == [(123, 1), (123, 3), ("focus", 123)]
    assert -1280 <= rect.left < rect.right <= 0
    assert resizable.grabbed is None


def test_grab_restore_on_current_monitor_and_retry_failed_placement(resizable):
    resizable.placement.show = 3
    assert resizable.action("Grab window")
    resizable.monitor_from_window = lambda handle, flags: 2
    write = resizable.set_placement
    resizable.set_placement = lambda *args: False
    assert not resizable.action("Restore window")
    resizable.set_placement = write
    assert resizable.action("Restore window")
    rect = resizable.placement.normal
    assert rect.right <= 0 and rect.right - rect.left == 1100 and resizable.placement.show == 3
    assert resizable.grabbed is None


@pytest.mark.parametrize("invalid", ["fixed", "tool", "closed", "reassigned", "minimized", "maximized"])
def test_grab_skips_unsupported_and_stale_targets(resizable, invalid):
    if invalid in ("fixed", "tool"):
        resizable.style = lambda handle, field: 0 if invalid == "fixed" else 0x50080
        assert not resizable.action("Grab window")
    else:
        assert resizable.action("Grab window")
        resizable.events.clear()
        resizable.is_window = lambda handle: invalid != "closed"
        if invalid == "reassigned":
            resizable._window_owner = lambda handle: (55, 1234)
        if invalid in ("minimized", "maximized"):
            resizable.placement.show = 2 if invalid == "minimized" else 3
        assert not resizable.action("Move window left")
    assert not resizable.events and resizable.grabbed is None


def test_minimize_uses_native_command_and_move_cannot_wrap(desktop):
    assert desktop.action("Minimize window")
    assert not desktop.action("Move window right")
    assert desktop.action("Move window left")
    desktop.monitor_from_window = lambda handle, flags: 2
    assert not desktop.action("Move window left")
    assert desktop.action("Move window right")
    assert desktop.events == [(123, 6), "WIN+SHIFT+LEFT", "WIN+SHIFT+RIGHT"]


def test_restores_only_the_latest_minimized_window_once(desktop):
    assert not desktop.action("Restore window")
    assert desktop.action("Minimize window")
    desktop.foreground = lambda: 456
    assert desktop.action("Minimize window")
    desktop.foreground = lambda: 789
    assert desktop.action("Restore window")
    assert not desktop.action("Restore window")
    assert desktop.events == [(123, 6), (456, 6), (456, 0x112, 0xF120, 0), ("focus", 456)]


@pytest.mark.parametrize("check", ["is_window", "is_minimized", "_window_owner"])
def test_discard_closed_restored_or_reassigned_window(desktop, check):
    assert desktop.action("Minimize window")
    setattr(desktop, check, lambda handle: False)
    assert not desktop.action("Restore window")
    assert desktop.last_minimized is None
    assert desktop.events == [(123, 6)]


def test_restore_skips_failed_minimize_and_retries_failed_post(desktop):
    show = desktop.show_window
    desktop.show_window = lambda *args: False
    assert not desktop.action("Minimize window")
    assert not desktop.action("Restore window")
    desktop.show_window = show
    assert desktop.action("Minimize window")
    post = desktop.post_message
    desktop.post_message = lambda *args: False
    assert not desktop.action("Restore window")
    desktop.post_message = post
    assert desktop.action("Restore window")


@pytest.mark.parametrize("other", [None, (0, -1080, 1920, 1080), (0, 1080, 1280, 960)])
def test_single_and_stacked_displays_stay_put(desktop, other):
    monitors = {1: ("Primary", (0, 0, 1920, 1080))}
    if other:
        monitors[2] = ("Vertical", other)
    desktop._monitors = lambda: monitors
    assert not desktop.action("Move window right")
    assert not desktop.action("Move window left")
    assert not desktop.events


def test_window_command_skips_lost_focus_shell_and_pressed_modifiers(desktop):
    desktop.key_state = lambda vk: 0x8000
    assert not desktop.action("Move window left")
    desktop.key_state = lambda vk: 0
    desktop.foreground = iter([123, 124, 123, 124, None, 123]).__next__
    assert not desktop.action("Move window left")
    assert not desktop.action("Minimize window")
    assert not desktop.action("Minimize window")
    desktop.window_class = lambda handle, buf, size: setattr(buf, "value", "Shell_TrayWnd") or 1
    assert not desktop.action("Minimize window")
    assert not desktop.events


@pytest.mark.parametrize("gap,expected", [(.07, True), (.14, True), (.2, False), (.35, False)])
def test_flick_survives_only_short_camera_gaps_and_needs_a_fresh_palm(gap, expected):
    output = Output()
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    profile = default_profile("Desktop")
    settings = {**DEFAULTS, "window_gestures": True}

    def feed(t, x=None):
        hands = (Pose("Palm", center=(x, .4)),) if x else ()
        controller.tick(SimpleNamespace(timestamp=t, hands=hands), settings, profile, t)

    for t in [1, 1.17, 1.2, 1.23]:
        feed(t, .62)
    feed(1.26)
    assert not controller.gesture.armed and output.events[-1] == "release"
    feed(1.23 + gap, .42)
    assert not controller.commands.count
    feed(1.26 + gap, .41)
    assert controller.commands.count == int(expected)
    assert (("action", "Move window left") in output.events) == expected


def test_emergency_stop_clears_a_partial_flick_even_after_a_missing_frame():
    controller = Controller(Output())
    controller.state_to(State.ACTIVE)
    settings = {**DEFAULTS, "window_gestures": True}
    profile = default_profile("Desktop")
    for time in (1, 1.18, 1.22):
        controller.tick(snapshot(time, "Palm"), settings, profile, time)
    controller.tick(SimpleNamespace(timestamp=1.25, hands=()), settings, profile, 1.25)
    controller.state_to(State.STANDBY)
    controller.state_to(State.ACTIVE)
    for time in (1.28, 1.31):
        data = SimpleNamespace(timestamp=time, hands=(Pose("Palm", center=(.3, .44)),))
        controller.tick(data, settings, profile, time)
    assert not controller.commands.count and not controller.gesture.armed
