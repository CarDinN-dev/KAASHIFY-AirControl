"""Least-privilege Windows input and fixed system actions."""

import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import os
import subprocess
import sys
import winreg

from .gestures import clamp

HOTKEY_ID = 0x41C0
HOTKEYS = (
    ("Ctrl+Alt+F10", 0x4003, 0x79),
    ("Ctrl+Alt+Shift+F9", 0x4007, 0x78),
    ("Ctrl+Alt+Pause", 0x4003, 0x13),
)
MODIFIERS = {"CTRL": 0x11, "ALT": 0x12, "SHIFT": 0x10, "WIN": 0x5B}
KEYS = {
    **MODIFIERS, **{x: ord(x) for x in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"},
    **{f"F{n}": 0x6F + n for n in range(1, 25)},
    "BACKSPACE": 8, "TAB": 9, "ENTER": 13, "ESC": 27, "SPACE": 32,
    "PAGEUP": 33, "PAGEDOWN": 34, "END": 35, "HOME": 36, "LEFT": 37,
    "UP": 38, "RIGHT": 39, "DOWN": 40, "DELETE": 46, "PLUS": 0xBB, "MINUS": 0xBD,
    "MUTE": 0xAD, "VOLDOWN": 0xAE, "VOLUP": 0xAF, "NEXT": 0xB0,
    "PREVIOUS": 0xB1, "PLAY": 0xB3,
}
ACTION_KEYS = {
    "Switch application": "ALT+TAB", "Task View": "WIN+TAB",
    "Previous desktop": "WIN+CTRL+LEFT", "Next desktop": "WIN+CTRL+RIGHT",
    "New desktop": "WIN+CTRL+D",
    "Maximize window": "WIN+UP", "Snap left": "WIN+LEFT", "Snap right": "WIN+RIGHT",
    "Show desktop": "WIN+D", "Search": "WIN+S", "File Explorer": "WIN+E",
    "Screenshot": "WIN+SHIFT+S", "Notifications": "WIN+N",
    "Volume up": "VOLUP", "Volume down": "VOLDOWN", "Mute": "MUTE",
    "Play or pause": "PLAY", "Next track": "NEXT", "Previous track": "PREVIOUS",
    "Zoom in": "CTRL+PLUS", "Zoom out": "CTRL+MINUS",
    "Next slide": "PAGEDOWN", "Previous slide": "PAGEUP",
    "Start presentation": "F5", "End presentation": "ESC", "Presentation pointer": "CTRL+L",
}
ACTIONS = tuple(ACTION_KEYS) + ("Minimize window", "Lock computer", "Brightness up", "Brightness down")
SW_MINIMIZE = 6
SW_NORMAL, SW_MAXIMIZE = 1, 3
WS_THICKFRAME, WS_MAXIMIZEBOX, WS_EX_TOOLWINDOW = 0x40000, 0x10000, 0x80
WM_SYSCOMMAND = 0x0112
SC_RESTORE = 0xF120
SENSITIVE = {"Lock computer", "Screenshot"}
BUTTONS = {"left": (0x02, 0x04), "right": (0x08, 0x10), "middle": (0x20, 0x40)}


def keycodes(chord):
    names = chord.upper().replace(" ", "").split("+")
    if (not 1 <= len(names) <= 5 or len(set(names)) != len(names)
            or any(name not in MODIFIERS for name in names[:-1])
            or names[-1] not in KEYS or names[-1] in MODIFIERS):
        raise ValueError("Use one key with optional Ctrl, Alt, Shift or Win modifiers, e.g. Ctrl+Shift+S.")
    return tuple(KEYS[name] for name in names)


class Mouse(c.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class Key(c.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class InputData(c.Union):
    _fields_ = [("mouse", Mouse), ("key", Key)]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("data", InputData)]


class PhysicalMonitor(c.Structure):
    _fields_ = [("handle", w.HANDLE), ("description", w.WCHAR * 128)]


class MonitorInfo(c.Structure):
    _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT),
                ("flags", w.DWORD), ("name", w.WCHAR * 32)]


class Placement(c.Structure):
    _fields_ = [("length", w.UINT), ("flags", w.UINT), ("show", w.UINT),
                ("minimum", w.POINT), ("maximum", w.POINT), ("normal", w.RECT)]


def fit_window(area, width, height, center=None):
    left, top, wide, high = area
    width, height = min(width, wide), min(height, high)
    x, y = center or (left + wide // 2, top + high // 2)
    x = clamp(x - width // 2, left, left + wide - width)
    y = clamp(y - height // 2, top, top + high - height)
    return w.RECT(x, y, x + width, y + height)


def bind(dll, name, result, *types):
    method = getattr(dll, name)
    method.restype = result
    method.argtypes = types
    return method


def normalized_axis(coordinate, origin, length):
    return clamp((coordinate - origin) / max(length - 1, 1))


class Windows:
    def __init__(self):
        self.user = c.WinDLL("user32", use_last_error=True)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        self.send = bind(self.user, "SendInput", w.UINT, w.UINT, c.POINTER(Input), c.c_int)
        self.foreground = bind(self.user, "GetForegroundWindow", w.HWND)
        self.show_window = bind(self.user, "ShowWindowAsync", w.BOOL, w.HWND, c.c_int)
        self.is_minimized = bind(self.user, "IsIconic", w.BOOL, w.HWND)
        self.post_message = bind(self.user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.last_minimized = None
        self.grabbed = self.undo = None
        self.style = bind(self.user, "GetWindowLongW", w.LONG, w.HWND, c.c_int)
        self.get_placement = bind(self.user, "GetWindowPlacement", w.BOOL, w.HWND, c.POINTER(Placement))
        self.set_placement = bind(self.user, "SetWindowPlacement", w.BOOL, w.HWND, c.POINTER(Placement))
        self.monitor_info = bind(self.user, "GetMonitorInfoW", w.BOOL, w.HANDLE, c.POINTER(MonitorInfo))
        self.window_class = bind(self.user, "GetClassNameW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
        self.focus = bind(self.user, "SetForegroundWindow", w.BOOL, w.HWND)
        self.is_window = bind(self.user, "IsWindow", w.BOOL, w.HWND)
        self.key_state = bind(self.user, "GetAsyncKeyState", c.c_short, c.c_int)
        self.window_process = bind(self.user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
        self.open_process = bind(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        self.process_name = bind(kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE,
                                 w.DWORD, w.LPWSTR, c.POINTER(w.DWORD))
        self.close_handle = bind(kernel, "CloseHandle", w.BOOL, w.HANDLE)
        self.register = bind(self.user, "RegisterHotKey", w.BOOL, w.HWND, c.c_int, w.UINT, w.UINT)
        self.unregister = bind(self.user, "UnregisterHotKey", w.BOOL, w.HWND, c.c_int)
        self.cursor = bind(self.user, "GetCursorPos", w.BOOL, c.POINTER(w.POINT))
        self.monitor_from_window = bind(self.user, "MonitorFromWindow", w.HANDLE, w.HWND, w.DWORD)
        self.display = "All displays"
        self.buttons = set()
        self.keys = {}

    def register_stop(self, handle):
        for name, modifiers, key in HOTKEYS:
            if self.register(handle, HOTKEY_ID, modifiers, key):
                return name
        return ""

    def _input(self, payload, kind):
        packet = Input(kind, payload)
        if self.send(1, c.byref(packet), c.sizeof(packet)) != 1:
            raise OSError("Windows rejected input. Check the foreground window and desktop permissions.")

    def _mouse(self, flags, x=0, y=0, data=0):
        self._input(InputData(mouse=Mouse(x, y, data & 0xFFFFFFFF, flags, 0, 0)), 0)

    def _key(self, vk, scan, flags):
        self._input(InputData(key=Key(vk, scan, flags, 0, 0)), 1)

    def _monitors(self):
        callback_type = c.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, c.POINTER(w.RECT), w.LPARAM)
        enumerate_monitors = bind(self.user, "EnumDisplayMonitors", w.BOOL, w.HDC,
                                  c.POINTER(w.RECT), callback_type, w.LPARAM)
        displays = {}

        @callback_type
        def collect(monitor, dc, rect, data):
            details = MonitorInfo()
            details.size = c.sizeof(details)
            if self.monitor_info(monitor, c.byref(details)):
                area = details.monitor
                displays[monitor] = (details.name.split("\\")[-1],
                                     (area.left, area.top, area.right - area.left, area.bottom - area.top))
            return True

        enumerate_monitors(None, None, collect, 0)
        return displays

    def displays(self):
        return dict(self._monitors().values())

    def _window_owner(self, handle):
        pid = w.DWORD()
        thread = self.window_process(handle, c.byref(pid))
        return (thread, pid.value) if thread and pid.value else None

    def _workspace(self, monitor):
        details = MonitorInfo(size=c.sizeof(MonitorInfo))
        if not self.monitor_info(monitor, c.byref(details)):
            return None
        # WINDOWPLACEMENT uses workspace coordinates, excluding taskbar offsets.
        work = details.work
        return (details.monitor.left, details.monitor.top, work.right - work.left, work.bottom - work.top)

    def _grab(self, handle):
        owner = self._window_owner(handle)
        if not owner or not self.style(handle, -16) & WS_THICKFRAME or self.style(handle, -20) & WS_EX_TOOLWINDOW:
            return False
        monitor = self.monitor_from_window(handle, 0)
        area = self._workspace(monitor)
        original = Placement(length=c.sizeof(Placement))
        if not area or not self.get_placement(handle, c.byref(original)) or original.show not in (SW_NORMAL, SW_MAXIMIZE):
            return False
        if self.grabbed and self.grabbed[:2] == (handle, owner) and original.show == SW_NORMAL:
            return False
        small = Placement.from_buffer_copy(original)
        small.show = SW_NORMAL
        rect = original.normal
        width, height = round(area[2] * .35), round(area[3] * .35)
        center = None
        if original.show == SW_NORMAL:
            width, height = min(width, rect.right - rect.left), min(height, rect.bottom - rect.top)
            center = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        small.normal = fit_window(area, width, height, center)
        if self.foreground() != handle or not self.set_placement(handle, c.byref(small)):
            return False
        self.grabbed = handle, owner, original, monitor
        # Apps can enforce a larger minimum size, pushing the far edge off screen.
        if self.get_placement(handle, c.byref(small)) and small.show == SW_NORMAL:
            rect = small.normal
            actual = rect.right - rect.left, rect.bottom - rect.top
            if actual[0] > width or actual[1] > height:
                small.normal = fit_window(area, *actual, center)
                self.set_placement(handle, c.byref(small))
        return True

    def destination(self, right):
        handle = self.grabbed[0] if self.grabbed else self.foreground()
        neighbor = self._neighbor(self.monitor_from_window(handle, 0), right)
        return self._monitors().get(neighbor, ("No display",))[0]

    def arrange(self, x, y, scale, layout=None):
        if not self.grabbed:
            return False
        handle, owner, original, monitor = self.grabbed
        if (not self.is_window(handle) or self._window_owner(handle) != owner
                or self.monitor_from_window(handle, 0) != monitor):
            self.grabbed = None
            return False
        area = self._workspace(monitor)
        current = Placement(length=c.sizeof(Placement))
        if not area or not self.get_placement(handle, c.byref(current)) or current.show != SW_NORMAL:
            return False
        left, top, width, height = area
        if layout:
            columns = 2
            rows = 2 if layout == "Quarters" else 1
            x, y = (.25 if x < .5 else .75), (.5 if rows == 1 else .25 if y < .5 else .75)
            wide, high = width//columns, height//rows
        else:
            wide, high = round(width*.35*scale), round(height*.35*scale)
        current.normal = fit_window(area, wide, high, (round(left+x*width), round(top+y*height)))
        if not self.set_placement(handle, c.byref(current)):
            return False
        if layout:
            self.undo, self.grabbed = self.grabbed[:3], None
        return True

    def _undo(self):
        if not self.undo:
            return False
        handle, owner, placement = self.undo
        if not self.is_window(handle) or self._window_owner(handle) != owner or self.is_minimized(handle):
            self.undo = None
            return False
        if not self.set_placement(handle, c.byref(placement)):
            return False
        self.undo = None
        if self.grabbed and self.grabbed[0] == handle:
            self.grabbed = None
        return True

    def _place_grabbed(self, name):
        handle, owner, original, source = self.grabbed
        current = Placement(length=c.sizeof(Placement))
        if (not self.is_window(handle) or self._window_owner(handle) != owner
                or not self.get_placement(handle, c.byref(current)) or current.show != SW_NORMAL):
            self.grabbed = None
            return False
        monitor = self.monitor_from_window(handle, 0)
        placement = Placement.from_buffer_copy(original)
        if name != "Restore window":
            if not self.style(handle, -16) & WS_MAXIMIZEBOX:
                return False
            monitor = self._neighbor(monitor, name == "Move window right")
            placement.show = SW_MAXIMIZE
        if not monitor:
            return False
        if monitor != source or name != "Restore window":
            area = self._workspace(monitor)
            if not area:
                return False
            rect = original.normal
            placement.maximum = w.POINT(-1, -1)
            placement.normal = fit_window(area, rect.right - rect.left, rect.bottom - rect.top)
        if not self.set_placement(handle, c.byref(placement)):
            return False
        if name != "Restore window":
            self.undo = handle, owner, original
        self.grabbed = None
        self.focus(handle)
        return True

    def _neighbor(self, current, right):
        monitors = self._monitors()
        if current not in monitors:
            return None
        left, top, width, height = monitors[current][1]
        candidates = []
        for handle, (_, (x, y, wide, high)) in monitors.items():
            gap = x - left - width if right else left - x - wide
            if gap >= 0:
                candidates.append((gap, abs(2 * (y - top) + high - height), handle))
        return min(candidates)[2] if candidates else None

    def _restore_window(self):
        if not self.last_minimized:
            return False
        handle, owner = self.last_minimized
        # A closed window's handle can be reassigned to another application.
        if not self.is_window(handle) or self._window_owner(handle) != owner or not self.is_minimized(handle):
            self.last_minimized = None
            return False
        if not self.post_message(handle, WM_SYSCOMMAND, SC_RESTORE, 0):
            return False
        self.last_minimized = None
        self.focus(handle)
        return True

    def _window_action(self, name):
        if name.startswith("Move window") and self.grabbed:
            return self._place_grabbed(name)
        handle = self.foreground()
        kind = c.create_unicode_buffer(128)
        if (not handle or not self.window_class(handle, kind, len(kind))
                or kind.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}):
            return False
        if name == "Grab window":
            return self._grab(handle)
        if name == "Minimize window":
            owner = self._window_owner(handle)
            if not owner or self.foreground() != handle or not self.show_window(handle, SW_MINIMIZE):
                return False
            self.last_minimized = (handle, owner)
            if self.grabbed and self.grabbed[0] == handle:
                self.grabbed = None
            return True

        current = self.monitor_from_window(handle, 0)
        right = name == "Move window right"
        # The Windows shortcut can wrap around at the outer edge.
        if not self._neighbor(current, right):
            return False
        if self.foreground() != handle or any(self.key_state(vk) & 0x8000 for vk in MODIFIERS.values()):
            return False
        original = Placement(length=c.sizeof(Placement))
        owner = self._window_owner(handle)
        saved = owner and self.get_placement(handle, c.byref(original)) if hasattr(self, "get_placement") else False
        self.shortcut("WIN+SHIFT+RIGHT" if right else "WIN+SHIFT+LEFT")
        self.undo = (handle, owner, original) if saved else None
        return True

    def virtual_bounds(self):
        return tuple(self.user.GetSystemMetrics(index) for index in (76, 77, 78, 79))

    def bounds(self):
        virtual = self.virtual_bounds()
        return virtual if self.display == "All displays" else self.displays().get(self.display, virtual)

    def position(self):
        x, y, width, height = self.bounds()
        point = w.POINT()
        if not self.cursor(c.byref(point)):
            return .5, .5
        return normalized_axis(point.x, x, width), normalized_axis(point.y, y, height)

    def move(self, xy):
        if self.display != "All displays":
            left, top, width, height = self.bounds()
            x, y, virtual_width, virtual_height = self.virtual_bounds()
            xy = (normalized_axis(left + xy[0] * (width - 1), x, virtual_width),
                  normalized_axis(top + xy[1] * (height - 1), y, virtual_height))
        self._mouse(0xC001, *(round(clamp(axis) * 65535) for axis in xy))

    def hold(self, button):
        if button not in self.buttons:
            self._mouse(BUTTONS[button][0])
            self.buttons.add(button)

    def up(self, button):
        if button in self.buttons:
            self._mouse(BUTTONS[button][1])
            self.buttons.discard(button)

    def click(self, button):
        self.hold(button)
        self.up(button)

    def scroll(self, value):
        axis, ticks = value
        self._mouse(0x1000 if axis == "h" else 0x800, data=120 * ticks)

    def shortcut(self, chord):
        pressed = []
        try:
            for vk in keycodes(chord):
                if self.key_state(vk) & 0x8000:
                    continue
                ext = int(vk in {33, 34, 35, 36, 37, 38, 39, 40, 46, 0x5B,
                                 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB3})
                self._key(vk, 0, ext)
                self.keys[(vk, 0)] = ext
                pressed.append((vk, 0))
        finally:
            for key in reversed(pressed):
                self._key_up(key)

    def _key_up(self, key):
        if key in self.keys:
            self._key(*key, self.keys[key] | 2)
            del self.keys[key]

    def type_character(self, character):
        if len(character) != 1 or not 32 <= ord(character) <= 126:
            raise ValueError("The virtual keyboard accepts printable English characters.")
        key = (0, ord(character))
        self._key(*key, 4)
        self.keys[key] = 4
        self._key_up(key)

    def release(self):
        for _ in range(2):
            for key in reversed(tuple(self.keys)):
                try:
                    self._key_up(key)
                except OSError:
                    continue
            for button in tuple(self.buttons):
                try:
                    self.up(button)
                except OSError:
                    continue
        return not (self.buttons or self.keys)

    def foreground_exe(self):
        process_id = w.DWORD()
        self.window_process(self.foreground(), c.byref(process_id))
        process = self.open_process(0x1000, False, process_id)
        if not process:
            return ""
        try:
            buffer = c.create_unicode_buffer(4096)
            length = w.DWORD(len(buffer))
            if self.process_name(process, 0, buffer, c.byref(length)):
                return Path(buffer.value).name.casefold()
            return ""
        finally:
            self.close_handle(process)

    def action(self, name):
        if name == "Undo window":
            return self._undo()
        if name == "Restore window":
            return self._place_grabbed(name) if self.grabbed else self._restore_window()
        if name in {"Grab window", "Minimize window", "Move window left", "Move window right"}:
            return self._window_action(name)
        if name == "Lock computer":
            if not self.user.LockWorkStation():
                raise OSError("Windows could not lock the session.")
        elif name == "End presentation":
            handle = self.foreground()
            class_name = c.create_unicode_buffer(64)
            powerpoint_show = (handle and self.window_class(handle, class_name, len(class_name))
                               and class_name.value.casefold() == "screenclass"
                               and self.foreground_exe() == "powerpnt.exe")
            self.shortcut("ESC")
            if powerpoint_show:
                # The controller schedules a cancellable second Escape.
                return "second escape"
        elif name.startswith("Brightness "):
            self._brightness(10 if name == "Brightness up" else -10)
        else:
            self.shortcut(ACTION_KEYS[name])

    def _brightness(self, change, handle=None, stop=None):
        dxva = c.WinDLL("dxva2", use_last_error=True)
        monitor = self.monitor_from_window(handle or self.foreground(), 2)
        count = w.DWORD()
        number = bind(dxva, "GetNumberOfPhysicalMonitorsFromHMONITOR", w.BOOL,
                      w.HANDLE, c.POINTER(w.DWORD))
        get_monitors = bind(dxva, "GetPhysicalMonitorsFromHMONITOR", w.BOOL,
                            w.HANDLE, w.DWORD, c.POINTER(PhysicalMonitor))
        destroy = bind(dxva, "DestroyPhysicalMonitors", w.BOOL, w.DWORD, c.POINTER(PhysicalMonitor))
        get = bind(dxva, "GetMonitorBrightness", w.BOOL, w.HANDLE, *(c.POINTER(w.DWORD),) * 3)
        set_value = bind(dxva, "SetMonitorBrightness", w.BOOL, w.HANDLE, w.DWORD)
        if not number(monitor, c.byref(count)) or not count.value:
            raise OSError("The foreground display does not expose DDC/CI brightness.")
        monitors = (PhysicalMonitor * count.value)()
        if not get_monitors(monitor, count, monitors):
            raise OSError("Windows could not access the foreground display.")
        supported = False
        try:
            for physical in monitors:
                low, current, high = w.DWORD(), w.DWORD(), w.DWORD()
                if get(physical.handle, c.byref(low), c.byref(current), c.byref(high)):
                    step = max(1, round((high.value - low.value) * abs(change) / 100))
                    value = min(high.value, max(low.value, current.value + (step if change > 0 else -step)))
                    if stop and (stop.is_set() or self.foreground() != handle):
                        return
                    supported |= bool(set_value(physical.handle, value))
        finally:
            destroy(count, monitors)
        if not supported:
            raise OSError("The foreground display did not accept DDC/CI brightness changes.")

    @staticmethod
    def launch(path):
        executable = Path(path)
        if not executable.is_file() or executable.suffix.casefold() != ".exe":
            raise OSError("Choose an existing local Windows executable.")
        subprocess.Popen([str(executable)], executable=str(executable), cwd=executable.parent)


def set_startup(enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        if enabled:
            if not getattr(sys, "frozen", False):
                raise ValueError("Start with Windows is available in the packaged app.")
            winreg.SetValueEx(key, "KAASHIFY AirControl", 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                winreg.DeleteValue(key, "KAASHIFY AirControl")
            except FileNotFoundError:
                pass
