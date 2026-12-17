"""Test real Win32 keyboard input in a temporary AirControl-owned window."""

from argparse import ArgumentParser
from ctypes import POINTER, WinDLL, byref
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from aircontrol.windows import PhysicalMonitor, Windows, bind, normalized_axis, w


class MouseTestWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.actions = []
        self.setWindowTitle("KAASHIFY AirControl — Native mouse test")
        self.resize(430, 270)

    def mousePressEvent(self, event):
        self.actions.append(("down", event.button().name))

    def mouseReleaseEvent(self, event):
        self.actions.append(("up", event.button().name))

    def mouseDoubleClickEvent(self, event):
        self.actions.append(("double", event.button().name))

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.actions.append(("drag", "LeftButton"))

    def wheelEvent(self, event):
        delta = event.angleDelta()
        self.actions.append(("scroll", "horizontal" if delta.x() else "vertical"))


def check_mouse(output):
    scratch = MouseTestWindow()
    scratch.show()
    scratch.activateWindow()
    QTest.qWait(100)
    handle = int(scratch.winId())
    client_to_screen = bind(output.user, "ClientToScreen", w.BOOL, w.HWND, POINTER(w.POINT))
    window_from_point = bind(output.user, "WindowFromPoint", w.HWND, w.POINT)
    original = w.POINT()
    if not output.cursor(byref(original)):
        raise OSError("Could not save the pointer position.")
    restore = bind(output.user, "SetCursorPos", w.BOOL, w.INT, w.INT)
    output.display = "All displays"
    left, top, width, height = output.virtual_bounds()

    def move(x, y):
        position = w.POINT(x, y)
        if not client_to_screen(w.HWND(handle), byref(position)):
            raise OSError("Could not map the temporary mouse test window.")
        output.move((normalized_axis(position.x, left, width), normalized_axis(position.y, top, height)))
        QTest.qWait(45)
        if not output.cursor(byref(position)) or window_from_point(position) != handle or output.foreground() != handle:
            raise RuntimeError("Mouse test stopped because the pointer or focus left the temporary test window.")

    try:
        if output.foreground() != handle:
            raise RuntimeError("Could not focus the temporary mouse test window.")
        move(75, 80)
        for button in ("left", "right", "middle", "double"):
            if button == "double":
                output.click("left")
                QTest.qWait(25)
                output.click("left")
            else:
                output.click(button)
            QTest.qWait(80)
        move(130, 100)
        output.hold("left")
        QTest.qWait(65)
        move(220, 140)
        output.release()
        output.scroll(("h", 1))
        output.scroll(("v", -1))
        QTest.qWait(120)
        expected = {("up", "LeftButton"), ("down", "RightButton"), ("down", "MiddleButton"),
                    ("double", "LeftButton"), ("drag", "LeftButton"), ("scroll", "horizontal"),
                    ("scroll", "vertical")}
        missing = expected.difference(scratch.actions)
        if missing:
            raise RuntimeError(f"The test window did not receive {sorted(missing)}. Received {scratch.actions}.")
        return sorted(expected)
    finally:
        output.release()
        restore(original.x, original.y)
        scratch.close()


def check_brightness(app, output):
    dxva = WinDLL("dxva2", use_last_error=True)
    count = bind(dxva, "GetNumberOfPhysicalMonitorsFromHMONITOR", w.BOOL, w.HANDLE, POINTER(w.DWORD))
    monitors = bind(dxva, "GetPhysicalMonitorsFromHMONITOR", w.BOOL, w.HANDLE, w.DWORD, POINTER(PhysicalMonitor))
    destroy = bind(dxva, "DestroyPhysicalMonitors", w.BOOL, w.DWORD, POINTER(PhysicalMonitor))
    read = bind(dxva, "GetMonitorBrightness", w.BOOL, w.HANDLE, *(POINTER(w.DWORD),) * 3)
    write = bind(dxva, "SetMonitorBrightness", w.BOOL, w.HANDLE, w.DWORD)

    def brightness(handle):
        minimum, value, maximum = w.DWORD(), w.DWORD(), w.DWORD()
        if read(handle, byref(minimum), byref(value), byref(maximum)):
            return minimum.value, value.value, maximum.value
        return None

    results = {}
    scratch = QWidget()
    scratch.setWindowTitle("KAASHIFY AirControl — Display brightness test")
    scratch.resize(350, 180)
    try:
        for screen in app.screens():
            scratch.move(screen.availableGeometry().center())
            scratch.show()
            scratch.activateWindow()
            QTest.qWait(90)
            handle = int(scratch.winId())
            if output.foreground() != handle:
                raise RuntimeError("Could not focus the temporary brightness test window.")
            display = output.monitor_from_window(handle, 2)
            number = w.DWORD()
            results[screen.name()] = "DDC/CI unavailable"
            if not count(display, byref(number)) or not number.value:
                continue
            physical = (PhysicalMonitor * number.value)()
            if not monitors(display, number, physical):
                continue
            originals = {}
            try:
                for item in physical:
                    value = brightness(item.handle)
                    if value is not None:
                        originals[item.handle] = value
                if not originals:
                    continue
                if any(maximum <= minimum for minimum, _, maximum in originals.values()):
                    raise RuntimeError("The display reported no adjustable brightness range.")
                initial = next(iter(originals.values()))
                action = "Brightness down" if initial[1] > initial[0] else "Brightness up"
                output.action(action)
                updated = [brightness(handle) for handle in originals]
                if not any(after and after[1] != before[1] for before, after in zip(originals.values(), updated)):
                    raise RuntimeError(f"No brightness change was visible to the driver on {screen.name()}.")
                results[screen.name()] = "DDC/CI brightness changed and restored"
            finally:
                try:
                    unrestored = []
                    for monitor, (_, value, _) in originals.items():
                        restored = brightness(monitor) if write(monitor, value) else None
                        if restored is None or restored[1] != value:
                            unrestored.append(monitor)
                    if unrestored:
                        raise RuntimeError(f"Could not restore the original brightness for {screen.name()}.")
                finally:
                    destroy(number, physical)
        return results
    finally:
        scratch.close()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--pointer", action="store_true", help="Move the pointer to each display and restore it.")
    parser.add_argument("--emergency", action="store_true", help="Send AirControl's registered emergency chord.")
    parser.add_argument("--mouse", action="store_true", help="Test mouse buttons, drag and wheels in a temporary window.")
    parser.add_argument("--brightness", action="store_true", help="Test compatible displays and restore brightness.")
    args = parser.parse_args()
    app = QApplication([])
    scratch = QLineEdit()
    scratch.setWindowTitle("KAASHIFY AirControl — Native input test")
    scratch.resize(420, 50)
    scratch.show()
    scratch.activateWindow()
    scratch.setFocus()
    QTest.qWait(150)
    output = Windows()
    handle = int(scratch.winId())

    def activate_check():
        if output.foreground() != handle or not scratch.hasFocus():
            raise RuntimeError("Test stopped because the temporary test field did not have focus.")

    try:
        # Windows may require an explicit user switch to the new test window.
        deadline = perf_counter() + 45
        while output.foreground() != handle and perf_counter() < deadline:
            QTest.qWait(75)
        activate_check()
        start = perf_counter()
        for character in "AirControl":
            activate_check()
            output.type_character(character)
        QTest.qWait(150)
        if scratch.text() != "AirControl":
            raise RuntimeError(f"Qt received {scratch.text()!r} from the temporary test input.")
        activate_check()
        output.shortcut("CTRL+A")
        output.type_character("!")
        QTest.qWait(150)
        if scratch.text() != "!":
            raise RuntimeError("Ctrl+A did not select and replace the temporary test input.")
        dpi = bind(output.user, "GetDpiForWindow", w.UINT, w.HWND)
        displays = output.displays()
        result = {"text_entry": "passed", "shortcut_and_replacement": "passed", "displays": displays,
                  "window_dpi": dpi(handle), "qt_display_scales": {
                      screen.name(): screen.devicePixelRatio() for screen in app.screens()
                  }}
        if args.pointer:
            original = w.POINT()
            if not output.cursor(byref(original)):
                raise OSError("Could not save the original pointer position.")
            restore = bind(output.user, "SetCursorPos", w.BOOL, w.INT, w.INT)
            checked = {}
            try:
                for display, (x, y, width, height) in displays.items():
                    activate_check()
                    output.display = display
                    output.move((.5, .5))
                    QTest.qWait(80)
                    position = w.POINT()
                    if not output.cursor(byref(position)):
                        raise OSError("Could not read the pointer position after moving it.")
                    if abs(position.x - x - width / 2) > 2 or abs(position.y - y - height / 2) > 2:
                        raise RuntimeError(f"The pointer did not reach the center of {display}.")
                    checked[display] = [position.x, position.y]
            finally:
                restore(original.x, original.y)
            result["pointer_center_per_display"] = checked
        if args.emergency:
            from aircontrol.app import MainWindow
            from aircontrol.control import State

            with TemporaryDirectory(prefix="aircontrol-native-") as temporary:
                window = MainWindow(Path(temporary))
                try:
                    if not window.hotkey:
                        raise RuntimeError("No emergency shortcut was available for registration.")
                    window.controller.state = State.ACTIVE
                    activate_check()
                    output.shortcut(window.hotkey)
                    QTest.qWait(150)
                    if window.controller.state == State.ACTIVE or "Emergency stop" not in window.controller.notice:
                        raise RuntimeError("The registered key chord did not deliver the emergency stop.")
                    result["global_emergency_stop"] = window.hotkey
                finally:
                    window.cleanup()
        if args.mouse:
            result["mouse_events"] = check_mouse(output)
        if args.brightness:
            result["brightness"] = check_brightness(app, output)
        result["test_duration_ms_including_waits"] = round((perf_counter() - start) * 1000, 2)
        print(json.dumps(result, indent=2))
    finally:
        output.release()
        scratch.close()


if __name__ == "__main__":
    main()
