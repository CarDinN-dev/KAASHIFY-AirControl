"""Replay AirControl gestures into real Windows targets with temporary test content."""

from argparse import ArgumentParser
from array import array
from ctypes import POINTER, WinDLL, byref
from dataclasses import replace
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from math import pi, sin
from pathlib import Path
import json
import os
import shutil
import site
import subprocess
from threading import Thread
from time import perf_counter
from types import SimpleNamespace
import wave

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from aircontrol.control import Controller, State
from aircontrol.gestures import Hand
from aircontrol.profiles import DEFAULTS, default_profile, validate_profile
from aircontrol.windows import Windows, bind, normalized_axis, w

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "build" / "end-to-end"
FIXTURES = ROOT / "tests" / "recorded_poses.json"
SESSIONS = {0x7: "locked", 0x8: "unlocked"}
PATTERN = (175, 34, 121)


def wait_for(test, message, seconds=10):
    end = perf_counter() + seconds
    while perf_counter() < end:
        result = test()
        if result:
            return result
        QTest.qWait(60)
    raise RuntimeError(message)


class Replay:
    def __init__(self):
        self.output = Windows()
        fixtures = {case["expected"]: case for case in json.loads(FIXTURES.read_text(encoding="utf-8"))}
        self.palm = Hand(**fixtures["Palm"]["hands"][-1])
        self.neutral = Hand(**fixtures["Neutral"]["hands"][0])
        self.fist = Hand(**fixtures["Fist"]["hands"][0])
        self.peace = Hand(**fixtures["Peace"]["hands"][0])
        self.point = replace(Hand(**fixtures["Point"]["hands"][0]), side="Left")
        points = list(self.point.points)
        points[4] = points[8]
        self.pinch = replace(self.point, points=tuple(points))
        assert self.palm.pose() == "Palm" and self.pinch.pose() == "Pinch index"

    def palm_at(self, x, y=.5):
        return self.position(self.palm, x, y)

    @staticmethod
    def position(hand, x, y):
        dx, dy = x - hand.center[0], y - hand.center[1]
        return replace(hand, points=tuple((a + dx, b + dy, c) for a, b, c in hand.points))

    def hands(self, binding, elapsed):
        if binding.startswith("Swipe "):
            dx, dy = {"Swipe right": (1, 0), "Swipe left": (-1, 0),
                      "Swipe up": (0, -1), "Swipe down": (0, 1)}[binding]
            shift = min(.22, max(0, elapsed - .32))
            other = self.palm_at(.5 + dx * shift, .5 + dy * shift)
        else:
            other = {"Off-hand point": self.point, "Off-hand pinch": self.pinch,
                     "Off-hand fist": self.fist, "Off-hand peace": self.peace}[binding]
        return self.neutral, replace(other, side="Left")

    def run(self, value, check_focus, mode="Desktop", kind="Action", confirm=False):
        profile = default_profile(mode)
        binding = "Off-hand point"
        if mode in {"Media", "Presentation"}:
            binding = next(key for key, command in profile["bindings"].items() if command == f"Action: {value}")
        elif kind == "Action":
            profile["bindings"][binding] = f"Action: {value}"
        else:
            profile["macros"]["Fixture input"] = {"confirm": False, "steps": [{"kind": kind, "value": value}]}
            profile["bindings"][binding] = "Macro: Fixture input"
        profile = validate_profile(profile)
        controller = Controller(self.output)
        controller.state_to(State.ACTIVE)
        start = perf_counter()
        try:
            while perf_counter() - start < 2:
                if not check_focus():
                    raise RuntimeError(f"The test window lost focus before sending {value}.")
                now = perf_counter()
                frame = SimpleNamespace(timestamp=now, hands=self.hands(binding, now - start))
                controller.tick(frame, DEFAULTS, profile, now)
                if controller.state is not State.ACTIVE:
                    raise RuntimeError(controller.notice)
                if controller.commands.pending:
                    if not confirm or controller.commands.count:
                        raise RuntimeError(f"Unexpected confirmation state for {value}.")
                    controller.commands.confirm(now)
                    controller.tick(frame, DEFAULTS, profile, now)
                    if controller.commands.last != value:
                        raise RuntimeError(controller.notice or f"The confirmed command {value} did not run.")
                    return
                if controller.commands.last == value and not controller.commands.steps:
                    if confirm:
                        raise RuntimeError(f"{value} ran without confirmation.")
                    return
                QTest.qWait(25)
            raise RuntimeError(f"AirControl did not issue {value}.")
        finally:
            controller.state_to(State.STANDBY)


def start_window(widget, output, title):
    widget.setWindowTitle(title)
    widget.show()
    widget.raise_()
    widget.activateWindow()
    handle = int(widget.winId())
    print(f"Ready for foreground: {title}", flush=True)
    wait_for(lambda: output.foreground() == handle, "The temporary test window could not take focus.", 45)
    return handle


def client_point(output, handle, x, y):
    point = w.POINT(x, y)
    transform = bind(output.user, "ClientToScreen", w.BOOL, w.HWND, POINTER(w.POINT))
    if not transform(handle, byref(point)):
        raise OSError("Could not map the temporary test window.")
    return point


def move_pointer(output, point):
    left, top, width, height = output.virtual_bounds()
    output.move((normalized_axis(point.x, left, width), normalized_axis(point.y, top, height)))


def window_gestures(replay):
    import win32gui

    output = replay.output
    monitors = sorted(output._monitors().items(), key=lambda entry: entry[1][1][0])
    if len(monitors) != 2 or monitors[0][1][1][0] + monitors[0][1][1][2] > monitors[1][1][1][0]:
        raise RuntimeError("This check needs two side-by-side displays.")
    screens = [handle for handle, _ in monitors]
    window = QLabel("AirControl     /     Window gesture check")
    window.setAlignment(Qt.AlignmentFlag.AlignCenter)
    window.setStyleSheet("background:#151925;color:#eef2fc;font-size:24px")
    window.resize(570, 320)
    handle = start_window(window, output, "AirControl — Window gesture check")
    controller = Controller(output)
    controller.state_to(State.ACTIVE)
    settings = {**DEFAULTS, "window_gestures": True}
    profile = default_profile("Desktop")
    commands = controller.commands
    native_action = output.action

    def guarded_action(name):
        if output.grabbed and output.grabbed[0] != handle:
            raise RuntimeError("Refusing to move a window outside the test.")
        if output.foreground() != handle or (name == "Restore window" and not output.grabbed):
            raise RuntimeError(f"Refusing to send {name} outside the test window.")
        return native_action(name)

    def feed(hand):
        now = perf_counter()
        controller.tick(SimpleNamespace(timestamp=now, hands=(hand,)), settings, profile, now)
        if controller.state != State.ACTIVE:
            raise RuntimeError(controller.notice)
        QTest.qWait(30)

    def screen():
        return screens.index(output.monitor_from_window(handle, 2))

    restores = []
    zoomed = bind(output.user, "IsZoomed", w.BOOL, w.HWND)

    def grab(maximized, later):
        if maximized:
            window.showMaximized()
        else:
            window.showNormal()
            window.resize(820, 480)
        QTest.qWait(350)
        for _ in range(18):
            feed(replay.palm_at(.50, .62))
        display, rect, count = screen(), win32gui.GetWindowRect(handle), commands.count
        if bool(zoomed(handle)) != maximized:
            raise RuntimeError("Wrong starting window state.")
        for _ in range(20):
            feed(replay.position(replay.fist, .50, .62))
        small = win32gui.GetWindowRect(handle)
        area = output._workspace(screens[display])
        if (commands.count != count + 1 or not output.grabbed or zoomed(handle) or screen() != display
                or win32gui.IsIconic(handle) or not win32gui.IsWindowVisible(handle)
                or abs(small[2] - small[0] - area[2] * .35) > 2
                or abs(small[3] - small[1] - area[3] * .35) > 2):
            raise RuntimeError(f"Expected a single grab, got {commands.last} at {small} in {area}.")
        if later:
            for _ in range(22):
                feed(replay.palm_at(.5, .62))
            if win32gui.GetWindowRect(handle) != small or commands.count != count + 1:
                raise RuntimeError("Opening a stationary fist moved the window.")
        return display, rect, count

    def grab_restore(maximized, later):
        display, rect, count = grab(maximized, later)
        for y in (.55, .47, .40, .36, .33):
            feed(replay.palm_at(.5, y))
        QTest.qWait(300)
        after = win32gui.GetWindowRect(handle)
        if (commands.count != count + 2 or commands.last != "Restore window" or screen() != display
                or bool(zoomed(handle)) != maximized or any(abs(a - b) > 2 for a, b in zip(rect, after))):
            raise RuntimeError(f"Restore changed placement or state on display {display}: {rect} to {after}.")
        wait_for(lambda: output.foreground() == handle, "The restored window did not regain focus.", 4)
        restores.append({"display": display + 1, "maximized": maximized, "delayed": later,
                         "position_and_size_preserved": True, "focused": True})

    def throw(later):
        display, _, count = grab(not later, later)
        direction = 1 if display == 0 else -1
        if not later:
            for offset in (.04, .09):
                feed(replay.position(replay.fist, .5 + direction * offset, .62))
        for offset in ((.04, .08, .12, .16) if later else (.12, .16, .17)):
            feed(replay.palm_at(.5 + direction * offset, .62))
        QTest.qWait(300)
        if (screen() == display or not zoomed(handle) or output.grabbed or commands.count != count + 2
                or output.foreground() != handle):
            raise RuntimeError(f"Throw failed from display {display + 1} after {commands.last}.")
        return {"from": display + 1, "to": screen() + 1, "delayed": later, "maximized": True}

    output.action = guarded_action
    try:
        window.showMaximized()
        wait_for(lambda: zoomed(handle), "Window did not maximize.")
        for i in range(45):
            feed(replay.palm_at(.34 + i * .007))
        for _ in range(3):
            feed(replay.fist)
        if commands.count or not zoomed(handle):
            raise RuntimeError("Ordinary movement triggered a window action.")
        grab_restore(True, False)
        grab_restore(False, True)
        throws = [throw(False), throw(True)]
        moves = []
        first = screen()
        for target in (first, 1 - first, 1 - first, first):
            before = screen()
            for _ in range(20):
                feed(replay.palm_at(.5))
            count = commands.count
            direction = "right" if target else "left"
            for i in range(1, 7):
                feed(replay.palm_at(.5 + (.04 if target else -.04) * i))
            QTest.qWait(220)
            expected = f"Move window {direction}"
            if before == target:
                expected = f"Skipped · {expected}"
            if screen() != target or commands.count != count + (before != target) or commands.last != expected:
                raise RuntimeError(f"Expected {expected} on display {target}, got {commands.last} on {screen()}.")
            moves.append([direction, monitors[screen()][1][0], before != target])
            if before != target and target != first:
                grab_restore(False, False)
                grab_restore(True, True)
        return {"throws": throws, "restores": restores, "ordinary_motion_actions": 0,
                "flick_direction_display_moved": moves}
    finally:
        output.action = native_action
        controller.state_to(State.STANDBY)
        window.close()


def screenshot(app, replay):
    import psutil
    import win32gui
    import win32process

    clip = app.clipboard()
    original = QMimeData()
    for mime in clip.mimeData().formats():
        original.setData(mime, clip.mimeData().data(mime))
    pattern = QLabel("AirControl screenshot test")
    pattern.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
    pattern.setStyleSheet(f"background:rgb{PATTERN};color:white;font-size:20px")
    pattern.resize(640, 340)
    output = replay.output
    handle = start_window(pattern, output, "AirControl — Screenshot fixture")
    QTest.qWait(400)
    first, last = client_point(output, handle, 60, 100), client_point(output, handle, 430, 260)
    initial_pos = w.POINT()
    output.cursor(byref(initial_pos))
    restore_cursor = bind(output.user, "SetCursorPos", w.BOOL, w.INT, w.INT)
    sequence = bind(output.user, "GetClipboardSequenceNumber", w.DWORD)
    def snip_overlay():
        lid = win32gui.WindowFromPoint((first.x, first.y))
        if not lid:
            return False
        _, pid = win32process.GetWindowThreadProcessId(lid)
        try:
            return psutil.Process(pid).name().lower() in {"snippingtool.exe", "screenclippinghost.exe"}
        except psutil.NoSuchProcess:
            return False

    changed = False
    try:
        replay.run("Screenshot", lambda: output.foreground() == handle, confirm=True)
        wait_for(snip_overlay, "Windows Snipping Tool did not expose its capture overlay.", 12)
        QTest.qWait(350)
        baseline = sequence()
        move_pointer(output, first)
        QTest.qWait(120)
        if not snip_overlay():
            raise RuntimeError("The capture overlay closed before selection.")
        output.hold("left")
        QTest.qWait(120)
        move_pointer(output, last)
        QTest.qWait(160)
        output.release()
        wait_for(lambda: sequence() != baseline and not clip.image().isNull(),
                 "Snipping Tool did not put an image on the clipboard.", 12)
        changed = True
        image = clip.image()
        a, b, c, _ = image.pixelColor(image.width() // 2, image.height() // 2).getRgb()
        size = (image.width(), image.height())
        matched = sum(abs(x - y) for x, y in zip((a, b, c), PATTERN)) < 35
        if not matched or abs(size[0] - 370) > 3 or abs(size[1] - 160) > 3:
            raise RuntimeError(f"Unexpected snip size {size} or pattern mismatch (color matched: {matched}).")
        artifact = BASE / "screenshot-fixture.png"
        if not image.save(str(artifact)):
            raise OSError("Could not save the verified test snip.")
        return {"pixels": [image.width(), image.height()], "test_image": str(artifact.relative_to(ROOT))}
    finally:
        output.release()
        if snip_overlay():
            output.shortcut("ESC")
        if changed:
            clip.setMimeData(original)
            WinDLL("ole32").OleFlushClipboard()
        restore_cursor(initial_pos.x, initial_pos.y)
        pattern.close()


class Game(QWidget):
    def __init__(self):
        super().__init__()
        self.resize(590, 320)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.player = QLabel("●", self)
        self.player.setStyleSheet("font-size: 28px; color: #283f9b")
        self.player.setFixedSize(32, 32)
        self.player.move(55, 150)
        self.score = 0
        self.points = QLabel("Points: 0", self)
        self.points.move(24, 20)
        self.points.setFixedWidth(200)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Right:
            self.player.move(self.player.x() + 30, self.player.y())
        elif event.key() == Qt.Key.Key_Space and self.player.x() >= 85:
            self.score += 1
            self.points.setText(f"Points: {self.score}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.player.x() >= 85:
            self.score += 1
            self.points.setText(f"Points: {self.score}")


def gaming(replay):
    game = Game()
    handle = start_window(game, replay.output, "AirControl — Local keyboard game")
    game.setFocus()
    guard = lambda: replay.output.foreground() == handle
    original_pointer = w.POINT()
    replay.output.cursor(byref(original_pointer))
    try:
        replay.run("RIGHT", guard, mode="Gaming", kind="Shortcut")
        wait_for(lambda: game.player.x() == 85, "The game player did not move right.")
        replay.run("SPACE", guard, mode="Gaming", kind="Shortcut")
        wait_for(lambda: game.score == 1, "The game's score did not update.")
        move_pointer(replay.output, client_point(replay.output, handle, 230, 160))
        replay.run("Left click", guard, mode="Gaming", kind="Mouse")
        wait_for(lambda: game.score == 2, "The game did not receive the mapped mouse click.")
        return {"player_x": game.player.x(), "score": game.score, "inputs": ["Right", "Space", "Left click"]}
    finally:
        bind(replay.output.user, "SetCursorPos", w.BOOL, w.INT, w.INT)(original_pointer.x, original_pointer.y)
        game.close()


def presentation(replay):
    import win32gui
    import win32com.client

    powerpoint = win32com.client.Dispatch("PowerPoint.Application")
    powerpoint.Visible = True
    original_pos = w.POINT()
    if not replay.output.cursor(byref(original_pos)):
        raise RuntimeError("Could not save the original pointer position.")
    deck = powerpoint.Presentations.Add()
    try:
        for number in (1, 2, 3):
            slide = deck.Slides.Add(number, 12)
            slide.Shapes.AddTextbox(1, 36, 40, 550, 200).TextFrame.TextRange.Text = f"AirControl test slide {number}"
        filename = BASE / f"AirControl-display-test-{os.getpid()}.pptx"
        deck.SaveAs(str(filename), 24)
        deck.SlideShowSettings.ShowPresenterView = False
        deck.Windows.Item(1).Activate()
        guard = lambda: (replay.output.foreground_exe() == "powerpnt.exe" and
                         filename.stem in win32gui.GetWindowText(replay.output.foreground()))
        print("Ready for foreground: AirControl-display-test", flush=True)
        wait_for(guard, "The temporary PowerPoint document did not take focus.", 45)
        replay.run("Start presentation", guard, mode="Presentation")
        slide_guard = lambda: (guard() and
                               win32gui.GetClassName(replay.output.foreground()).lower() == "screenclass")
        wait_for(slide_guard, "The PowerPoint slide show did not take focus.")
        # PowerPoint can reject COM calls during its transition to full screen.
        QTest.qWait(450)
        show = deck.SlideShowWindow
        if show.View.CurrentShowPosition != 1:
            raise RuntimeError("PowerPoint did not start at the first slide.")
        replay.run("Next slide", slide_guard, mode="Presentation")
        wait_for(lambda: show.View.CurrentShowPosition == 2, "PowerPoint did not advance.")
        replay.run("Previous slide", slide_guard, mode="Presentation")
        wait_for(lambda: show.View.CurrentShowPosition == 1, "PowerPoint did not go back.")
        if not slide_guard():
            raise RuntimeError("The test show lost focus.")
        # PowerPoint hides the pointer when the mouse is on a different monitor.
        move_pointer(replay.output, client_point(replay.output, replay.output.foreground(), 380, 250))
        QTest.qWait(450)
        original_pointer = show.View.PointerType
        replay.run("Presentation pointer", slide_guard, mode="Presentation")
        wait_for(lambda: show.View.PointerType != original_pointer,
                 f"The PowerPoint pointer mode did not change from {original_pointer}.", 3)
        pointer = show.View.PointerType
        print(f"PowerPoint delivered slides 1, 2, 1. Pointer type changed from {original_pointer} to {pointer}.",
              flush=True)
        replay.run("End presentation", slide_guard, mode="Presentation")
        wait_for(lambda: not slide_guard(), "PowerPoint did not exit the slideshow.")
        QTest.qWait(450)
        if powerpoint.SlideShowWindows.Count:
            raise RuntimeError("PowerPoint kept the slide show open.")
        return {"slide_order": [1, 2, 1], "exited": True, "pointer_before": original_pointer,
                "pointer_after": pointer, "pointer_changed": pointer != original_pointer}
    finally:
        bind(replay.output.user, "SetCursorPos", w.BOOL, w.INT, w.INT)(original_pos.x, original_pos.y)
        QTest.qWait(250)
        deck.Saved = True
        deck.Close()


class MediaServer(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_POST(self):
        state = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.states.append(state)
        self.send_response(204)
        self.end_headers()


def media(replay):
    from pycaw.pycaw import AudioUtilities
    import win32gui
    import win32process
    import psutil

    media_files = BASE / "media-fixture"
    media_files.mkdir(exist_ok=True)
    for track in (1, 2):
        with wave.open(str(media_files / f"track{track}.wav"), "w") as audio:
            audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            samples = array("h", (round(175 * sin(2 * pi * (160 + track * 40) * i / 8000)) for i in range(64000)))
            audio.writeframes(samples.tobytes())
    shutil.copyfile(Path(__file__).with_name("windows_media_fixture.html"), media_files / "index.html")
    server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: MediaServer(*args, directory=str(media_files)))
    server.states = []
    Thread(target=server.serve_forever, daemon=True).start()
    edge = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    import tempfile
    isolated = tempfile.mkdtemp(prefix="edge-", dir=BASE)
    flag = f"--user-data-dir={isolated}"
    subprocess.Popen([str(edge), flag, "--disable-background-networking",
                      "--no-first-run", "--disable-sync", "--no-default-browser-check",
                      "--autoplay-policy=no-user-gesture-required", f"--app=http://127.0.0.1:{server.server_port}"])
    endpoint = AudioUtilities.GetSpeakers().EndpointVolume
    original = endpoint.GetMasterVolumeLevelScalar(), endpoint.GetMute()
    def belongs_to_test(hwnd):
        if not hwnd or "AirControl Media Fixture" not in win32gui.GetWindowText(hwnd):
            return False
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        try:
            return flag in psutil.Process(pid).cmdline()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return False

    guard = lambda: belongs_to_test(replay.output.foreground())
    try:
        print("Ready for foreground: AirControl Media Fixture", flush=True)
        wait_for(guard, "The isolated Edge media fixture did not take focus.", 45)
        wait_for(lambda: any(state["event"] == "playing" for state in server.states), "The fixture did not start playback.")
        for action, event in (("Play or pause", "pause"), ("Play or pause", "play"),
                              ("Next track", "nexttrack"), ("Previous track", "previoustrack")):
            previous_count = len(server.states)
            replay.run(action, guard, mode="Media")
            wait_for(lambda: any(state["event"] == event for state in server.states[previous_count:]),
                     f"The live media session did not receive {event}.")
        control_order = ("Volume down", "Volume up") if original[0] > .95 else ("Volume up", "Volume down")
        for action in control_order:
            previous = endpoint.GetMasterVolumeLevelScalar()
            replay.run(action, guard, mode="Media")
            expected = 1 if action == "Volume up" else -1
            wait_for(lambda: expected * (endpoint.GetMasterVolumeLevelScalar() - previous) > .001,
                     f"The Windows audio endpoint did not respond to {action}.")
        for _ in range(2):
            previous = endpoint.GetMute()
            replay.run("Mute", guard, mode="Media")
            wait_for(lambda: endpoint.GetMute() != previous, "The Windows audio endpoint did not toggle mute.")
        return {"playback": ["pause", "play", "nexttrack", "previoustrack"], "volume": list(control_order),
                "mute_toggles": 2}
    finally:
        endpoint.SetMasterVolumeLevelScalar(original[0], None)
        endpoint.SetMute(original[1], None)
        def close_test_window(hwnd, _):
            if belongs_to_test(hwnd):
                win32gui.PostMessage(hwnd, 0x0010, 0, 0)
        win32gui.EnumWindows(close_test_window, None)
        server.shutdown()
        server.server_close()


class LockWitness(QWidget):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.events = []

    def nativeEvent(self, event, message):
        packet = w.MSG.from_address(int(message))
        if packet.message == 0x02B1 and packet.wParam in SESSIONS:
            self.events.append(SESSIONS[packet.wParam])
            self.path.write_text(json.dumps({"events": self.events}, indent=2), encoding="utf-8")
        return super().nativeEvent(event, message)


def lock(replay):
    witness = LockWitness(BASE / "lock-events.json")
    handle = start_window(witness, replay.output, "AirControl — Lock and unlock test")
    terminal = WinDLL("wtsapi32", use_last_error=True)
    register = bind(terminal, "WTSRegisterSessionNotification", w.BOOL, w.HWND, w.DWORD)
    unregister = bind(terminal, "WTSUnRegisterSessionNotification", w.BOOL, w.HWND)
    if not register(handle, 0):
        raise OSError("Could not register for Windows lock and unlock events.")
    try:
        replay.run("Lock computer", lambda: replay.output.foreground() == handle, confirm=True)
        wait_for(lambda: "locked" in witness.events, "Windows did not report that the session locked.", 15)
        wait_for(lambda: "unlocked" in witness.events, "The session is locked and awaits the user's unlock.", 110)
        return {"events": witness.events}
    finally:
        unregister(handle)
        witness.close()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("feature", choices=("windows", "screenshot", "media", "presentation", "gaming", "lock"))
    args = parser.parse_args()
    BASE.mkdir(parents=True, exist_ok=True)
    site.addsitedir(str(BASE / "tools"))
    app = QApplication([])
    replay = Replay()
    outcome = {"feature": args.feature}
    try:
        outcome["result"] = screenshot(app, replay) if args.feature == "screenshot" else {
            "windows": window_gestures, "media": media, "presentation": presentation, "gaming": gaming, "lock": lock
        }[args.feature](replay)
    except Exception as error:
        outcome["error"] = str(error)
        raise
    finally:
        path = BASE / f"{args.feature}.json"
        path.write_text(json.dumps(outcome, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(outcome), flush=True)


if __name__ == "__main__":
    main()
