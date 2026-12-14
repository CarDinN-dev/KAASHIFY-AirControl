"""AirControl desktop entry point and runtime lifecycle."""

from argparse import ArgumentParser
from collections import deque
from copy import deepcopy
import ctypes as c
from ctypes import wintypes
from pathlib import Path
from time import perf_counter as monotonic
import os
import sqlite3
import sys

from PySide6.QtCore import QLockFile, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMessageBox, QScrollArea, QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget,
)

from . import APP_ID, PRODUCT, VERSION
from .control import Controller, STALE_AFTER, State
from .keyboard import Keyboard
from .pages import NAVIGATION, Page, button, combo
from .profiles import DEFAULTS, MODES, Store, default_profile, name_value
from .training import evaluate, features, prepare
from .vision import Camera, Tracker
from .visuals import ASSETS, Preview, label, logo, style
from .windows import HOTKEYS, HOTKEY_ID, Windows, set_startup

EDIT_PAGES = {"Gesture Studio", "Windows Controls", "Automation Studio", "Application Profiles",
              "Camera Calibration", "Settings", "Privacy and Security"}


class MainWindow(QMainWindow):
    def __init__(self, data_directory):
        super().__init__()
        self.data_directory = data_directory
        self.store = Store(data_directory / "settings.sqlite3")
        self.settings = self.store.settings()
        self.profiles = self.store.profiles()
        self.selected = self.settings["selected_profile"]
        if self.selected not in self.profiles:
            self.selected = self.settings["mode"]
        self.profile = self.profiles[self.selected]
        self.output = Windows()
        self.output.display = self.settings["screen"]
        self.controller = Controller(self.output)
        self.camera = None
        self.capture = self.calibration = None
        self.lesson = {}
        self.load_lesson()
        self.page = None
        self.title = ""
        self.last_render = self.last_chart = self.last_frame = self.last_foreground = 0.0
        self.notice = ""
        self.notice_expires = 0.0
        self.rates = deque(maxlen=60)
        self.setWindowTitle(PRODUCT)
        self.setWindowIcon(QIcon(str(ASSETS / "icon.ico")))
        self.setMinimumSize(845, 580)
        self.resize(1136, 805)
        root = QWidget()
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("Navigation")
        sidebar.setFixedWidth(218)
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(14, 18, 13, 13)
        mark = QHBoxLayout()
        mark.addWidget(logo(self.windowIcon(), 32))
        name = QVBoxLayout()
        name.setSpacing(0)
        name.addWidget(label("KAASHIFY", "Wordmark"))
        name.addWidget(label("AirControl", "Brand"))
        mark.addLayout(name)
        mark.addStretch()
        left.addLayout(mark)
        left.addSpacing(15)
        self.nav = QListWidget()
        self.nav.setObjectName("NavList")
        self.nav.setAccessibleName("AirControl pages")
        for title, glyph in NAVIGATION:
            item = QListWidgetItem(f"{glyph}   {title}")
            item.setData(Qt.ItemDataRole.UserRole, title)
            self.nav.addItem(item)
        left.addWidget(self.nav, 1)
        self.hotkey_text = label("", "Caption", True)
        left.addWidget(self.hotkey_text)
        shell.addWidget(sidebar)
        main = QFrame()
        main.setObjectName("MainArea")
        content = QVBoxLayout(main)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("TopBar")
        controls = QHBoxLayout(bar)
        controls.setContentsMargins(18, 10, 18, 10)
        controls.setSpacing(10)
        self.status = label("Camera off", "State")
        self.status.setAccessibleName("Camera and command status")
        self.mode = combo(MODES, self.settings["mode"])
        self.mode.setAccessibleName("Operating mode")
        self.camera_button = button("Start camera", self.toggle_camera)
        self.active_button = button("Activate commands", self.toggle_active, True)
        controls.addWidget(self.status)
        controls.addStretch()
        controls.addWidget(self.mode)
        controls.addWidget(self.camera_button)
        controls.addWidget(self.active_button)
        content.addWidget(bar)
        confirm = QFrame()
        confirm.setObjectName("Confirmation")
        confirm_layout = QHBoxLayout(confirm)
        self.confirm_text = label("", "State", True)
        confirmation_summary = QScrollArea()
        confirmation_summary.setWidgetResizable(True)
        confirmation_summary.setMaximumHeight(98)
        confirmation_summary.setWidget(self.confirm_text)
        confirm_layout.addWidget(confirmation_summary, 1)
        confirm_layout.addWidget(button("Cancel", self.cancel_confirmation))
        confirm_layout.addWidget(button("Confirm", self.accept_confirmation, True))
        self.confirm_panel = confirm
        confirm.hide()
        content.addWidget(confirm)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content.addWidget(self.scroll, 1)
        self.info = label("Camera and desktop commands are disabled.", "Caption", True)
        self.info.setContentsMargins(20, 8, 20, 10)
        content.addWidget(self.info)
        shell.addWidget(main, 1)
        self.overlay = QFrame(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                             Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput |
                             Qt.WindowType.WindowDoesNotAcceptFocus)
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.overlay.setObjectName("Card")
        self.overlay.setWindowIcon(self.windowIcon())
        overlay_layout = QVBoxLayout(self.overlay)
        overlay_layout.setContentsMargins(13, 9, 13, 10)
        heading = QHBoxLayout()
        heading.addWidget(logo(self.windowIcon(), 16))
        heading.addWidget(label(PRODUCT, "State"), 1)
        overlay_layout.addLayout(heading)
        self.overlay_label = label("", "Caption")
        overlay_layout.addWidget(self.overlay_label)
        self.overlay_landmarks = Preview(landmarks_only=True)
        overlay_layout.addWidget(self.overlay_landmarks)
        self.overlay_landmarks.hide()
        self.keyboard = Keyboard(self)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu(self)
        for title, handler in (("Show AirControl", self.showNormal), ("Stop camera and commands", self.stop_all),
                               ("Quit", self.quit_app)):
            action = QAction(title, menu)
            action.triggered.connect(handler)
            menu.addAction(action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.nav.currentItemChanged.connect(self.page_changed)
        self.mode.currentTextChanged.connect(self.select_mode)
        self.hotkey = self.output.register_stop(int(self.winId()))
        self.hotkey_text.setText(f"Emergency stop · {self.hotkey_name}")
        self.local_stop = QShortcut(QKeySequence("Escape"), self)
        self.local_stop.activated.connect(self.emergency)
        self.timer = QTimer(self, interval=16)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.safe_tick)
        self.timer.start()
        self.nav.setCurrentRow(0)
        self.apply_theme()
        self.apply_tray()
        self.refresh()

    def nativeEvent(self, event_type, message):
        packet = wintypes.MSG.from_address(int(message))
        if packet.message == 0x0312 and packet.wParam == HOTKEY_ID:
            self.emergency()
            return True, 0
        return super().nativeEvent(event_type, message)

    @property
    def hotkey_name(self):
        return self.hotkey or "Unavailable"

    def notify(self, message):
        self.notice, self.notice_expires = message, monotonic() + 8

    def guard(self, function):
        try:
            return function()
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as error:
            self.notify(str(error))
            return None

    def page_changed(self, current, _previous):
        if current:
            self.open_page(current.data(Qt.ItemDataRole.UserRole))

    def navigate(self, title):
        self.nav.setCurrentRow([name for name, _ in NAVIGATION].index(title))

    def open_page(self, title):
        if title in EDIT_PAGES and self.controller.state == State.ACTIVE:
            self.controller.state_to(State.STANDBY, "Paused while editing controls.")
        self.title = title
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.page = Page(self, title)
        self.scroll.setWidget(self.page)
        self.last_frame = 0.0
        self.refresh()

    def apply_theme(self):
        QApplication.instance().setStyleSheet(style(self.settings["theme"]))
        self.overlay_landmarks.theme = self.settings["theme"]
        if self.page:
            for widget in (self.page.preview, self.page.chart, getattr(self.page, "artwork", None)):
                if widget is not None:
                    widget.theme = self.settings["theme"]
                    widget.update()

    def apply_tray(self):
        self.tray.setVisible(self.settings["tray"] and QSystemTrayIcon.isSystemTrayAvailable())

    def display_choices(self):
        return ("All displays", *self.output.displays())

    def standby_or_disabled(self):
        return State.STANDBY if self.camera and not self.camera.stop.is_set() else State.DISABLED

    def start_camera(self):
        if self.camera and self.camera.open:
            return not self.camera.stop.is_set()
        width, height = map(int, self.settings["resolution"].split(" × "))
        self.camera = Camera(self.settings["camera"], (width, height), self.settings["fps"],
                             self.settings["low_light"], self.settings["adaptive"], .55)
        self.controller.state_to(State.STANDBY, "Starting camera in standby.")
        self.camera.start()
        self.rates.clear()
        self.last_frame = 0.0
        self.refresh()
        return True

    def toggle_camera(self):
        if self.standby_or_disabled() == State.STANDBY:
            self.stop_all()
        elif not self.start_camera():
            self.notify("Waiting for the previous camera session to close.")

    def stop_all(self):
        self.capture = self.calibration = None
        self.controller.state_to(State.DISABLED, "Camera and desktop commands are disabled.")
        if self.camera:
            self.camera.close()
        self.keyboard.clear()
        if self.page and self.page.preview:
            self.page.preview.show_snapshot(None, False, "Camera disabled")
        self.refresh()

    def toggle_active(self):
        if self.controller.state == State.ACTIVE:
            self.controller.state_to(State.STANDBY, "Commands paused.")
        elif self.controller.state == State.STANDBY and self.hotkey and self.title not in EDIT_PAGES:
            if self.camera.snapshot is None or monotonic() - self.camera.snapshot.timestamp >= STALE_AFTER:
                self.notify("Wait for a live camera feed before activating commands.")
            else:
                self.notice = ""
                self.controller.commands.error = ""
                self.controller.state_to(State.ACTIVE, "Show a neutral or pointing dominant hand to arm gestures.")
        self.refresh()

    def emergency(self):
        self.capture = self.calibration = None
        self.controller.state_to(self.standby_or_disabled(), f"Emergency stop ({self.hotkey_name}). Commands paused.")
        self.keyboard.clear()
        self.notice = ""
        if self.confirm_panel.isVisible():
            self.confirm_panel.hide()
        self.refresh()

    def accept_confirmation(self):
        now = monotonic()
        if (self.controller.state == State.ACTIVE and self.camera and
                self.controller.valid(self.camera.snapshot, now, self.settings)):
            self.guard(lambda: self.controller.commands.confirm(now))
        else:
            self.controller.release()
            self.notify("Confirmation cleared because live tracking was lost.")
        self.refresh()

    def cancel_confirmation(self):
        self.controller.release()
        self.refresh()

    def set_setting(self, key, value):
        def save():
            if key == "startup":
                set_startup(value)
            self.store.put_setting(key, value)
            self.settings[key] = value
            if key in {"camera", "resolution", "fps", "low_light", "adaptive"}:
                if self.standby_or_disabled() == State.STANDBY:
                    self.stop_all()
                    self.notify("Camera settings saved. Start the camera to apply them.")
            if key in {"confidence", "dominant", "two_hands", "bounds", "screen", "precision",
                       "confirm_ms", "drag_ms", "acceleration", "scroll_speed", "gaming_pointer", "window_gestures"}:
                self.controller.release()
            if key == "screen":
                self.output.display = value
            if key == "theme":
                self.apply_theme()
            if key == "tray":
                self.apply_tray()
            if key.startswith("keyboard_") and self.keyboard.isVisible():
                self.keyboard.place()
            self.refresh()

        self.guard(save)

    def select_mode(self, value):
        self.store.put_setting("mode", value)
        self.settings["mode"] = value
        self.select_profile(value)

    def select_profile(self, name):
        if name in self.profiles:
            self.selected = name
            self.store.put_setting("selected_profile", name)
            self.settings["selected_profile"] = name
            self.set_profile(self.profiles[name], manual=True)
            if self.title in {"Application Profiles", "Gesture Studio", "Windows Controls", "Gesture Library",
                              "Automation Studio"}:
                self.open_page(self.title)

    def set_profile(self, profile, manual=False):
        if manual or self.profile["name"] != profile["name"]:
            self.controller.release()
            self.load_lesson()
        self.profile = profile
        self.mode.blockSignals(True)
        self.mode.setCurrentText(profile["mode"])
        self.mode.blockSignals(False)

    def create_profile(self, name, mode):
        name = name_value(name)
        if name.casefold() in {item.casefold() for item in self.profiles}:
            raise ValueError("A profile with that name already exists.")
        self.save_profile({**default_profile(mode), "name": name})
        self.select_profile(name)

    def save_profile(self, profile):
        saved = self.store.save(profile)
        self.profiles[saved["name"]] = saved
        if self.profile["name"] == saved["name"]:
            self.profile = saved
        self.controller.release()
        self.notify(f"Saved {saved['name']}.")

    def delete_profile(self, name):
        self.store.delete(name)
        del self.profiles[name]
        self.select_profile(self.settings["mode"])

    def import_profile(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Import profile", "", "AirControl profiles (*.json)")
        if filename:
            profile = self.guard(lambda: self.store.import_file(filename))
            if profile:
                self.profiles[profile["name"]] = profile
                self.select_profile(profile["name"])
                self.notify("Profile imported with gesture mappings disabled.")

    def export_profile(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Export profile", f"{self.profile['name']}.json",
                                                   "AirControl profiles (*.json)")
        if filename:
            self.guard(lambda: self.store.export_file(filename, self.profile))

    def load_lesson(self, name=""):
        self.capture = None
        self.lesson = {"name": "", "kind": "Static", "threshold": .91, "examples": [], "negatives": [],
                       "target": "(Unassigned)"}
        self.lesson_message = "Record at least 3 gesture examples."
        if name in self.profile["models"]:
            self.lesson.update(name=name, **deepcopy(self.profile["models"][name]))
            self.lesson["target"] = self.profile["bindings"].get(f"Custom: {name}", "(Unassigned)")
        if self.controller.state == State.TRAINING:
            self.controller.state_to(self.standby_or_disabled())

    def start_capture(self, negative):
        key = "negatives" if negative else "examples"
        if self.capture or self.calibration:
            return
        if len(self.lesson[key]) >= 16:
            self.lesson_message = "This gesture already has 16 samples of that type."
            return
        if not self.start_camera():
            return
        now = monotonic()
        duration = 1.20 if self.lesson["kind"] == "Dynamic" else .50
        self.capture = {"key": key, "start": now + 1.1, "end": now + 1.1 + duration,
                        "anchor": None, "frames": [], "kind": self.lesson["kind"], "missing": False,
                        "side": None}
        self.controller.state_to(State.TRAINING, "Training suspends desktop input.")
        self.lesson_message = "Get ready. Show your hand clearly in the preview."

    def test_lesson(self):
        try:
            good, total, false, background = evaluate(self.lesson)
            self.lesson_message = f"Leave-one-out examples matched {good}/{total}. "
            if background:
                self.lesson_message += f"Background samples misclassified {false}/{background}."
            else:
                self.lesson_message += "Record background examples to estimate mistaken matches."
        except ValueError as error:
            self.lesson_message = str(error)

    def save_lesson(self):
        def save():
            title = name_value(self.lesson["name"])
            profile = deepcopy(self.profile)
            profile["models"][title] = {key: self.lesson[key] for key in ("kind", "threshold", "examples", "negatives")}
            trigger = f"Custom: {title}"
            if self.lesson["target"] == "(Unassigned)":
                profile["bindings"].pop(trigger, None)
            else:
                profile["bindings"][trigger] = self.lesson["target"]
            self.save_profile(profile)
            self.lesson_message = f"Saved {title} to {profile['name']}."
            self.open_page("Gesture Studio")
        self.guard(save)

    def start_calibration(self):
        if not self.capture and not self.calibration and self.start_camera():
            self.controller.state_to(State.TRAINING, "Sweep your pointing fingertip for 4 seconds.")
            self.calibration = monotonic() + 4, []
            self.notice = ""

    def reset_calibration(self):
        self.set_setting("bounds", DEFAULTS["bounds"])
        self.notify("Default pointer range restored.")

    def train_frame(self, snapshot, lead, other, now, fresh):
        if self.capture:
            capture = self.capture
            if now < capture["start"]:
                return
            if now <= capture["end"]:
                self.lesson_message = "Recording landmarks…"
                if fresh:
                    hand = other or lead
                    if hand is None or (capture["side"] and hand.side != capture["side"]):
                        capture["missing"] = True
                    else:
                        capture["side"] = hand.side
                        capture["anchor"] = capture["anchor"] or hand.center
                        capture["frames"].append(features(hand, capture["anchor"]))
                return
            self.capture = None
            self.controller.state_to(self.standby_or_disabled())
            try:
                if capture["missing"] or len(capture["frames"]) < 4 or capture["kind"] != self.lesson["kind"]:
                    raise ValueError("Sample discarded. Keep one hand clearly visible throughout recording.")
                self.lesson[capture["key"]].append(prepare(capture["frames"], capture["kind"]))
                self.lesson_message = f"{len(self.lesson['examples'])} examples · {len(self.lesson['negatives'])} background samples"
            except ValueError as error:
                self.lesson_message = str(error)
        if self.calibration:
            end, points = self.calibration
            if now < end:
                if fresh and lead is not None and lead.pose() == "Point":
                    points.append(lead.points[8][:2])
                return
            self.calibration = None
            self.controller.state_to(self.standby_or_disabled())
            if len(points) < 12:
                self.notify("Calibration needs more frames with the dominant index finger extended.")
                return
            x, y = (sorted(axis) for axis in zip(*points))
            edge = len(points) // 20
            bounds = [max(.02, x[edge]), max(.02, y[edge]),
                      min(.98, x[-1-edge]), min(.98, y[-1-edge])]
            if bounds[2] - bounds[0] < .18 or bounds[3] - bounds[1] < .18:
                self.notify("Calibration range was too small. Sweep across a wider rectangle.")
                return
            self.set_setting("bounds", bounds)
            self.notify("Pointer range saved.")

    def toggle_keyboard(self):
        if self.keyboard.isVisible():
            self.keyboard.hide()
            self.keyboard.clear()
        else:
            self.keyboard.place()
            self.keyboard.show()

    def keyboard_target(self):
        handle = self.output.foreground()
        if not handle or not self.output.is_window(handle):
            return False
        pid = wintypes.DWORD()
        self.output.window_process(handle, c.byref(pid))
        if pid.value == os.getpid():
            self.notify("Focus the application where you want to type.")
            return False
        return self.controller.commands.pending is None

    def camera_permissions(self):
        self.guard(lambda: os.startfile("ms-settings:privacy-webcam"))

    def open_notices(self):
        root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
        notices = root / "THIRD_PARTY_LICENSES.md"
        try:
            text = notices.read_text(encoding="utf-8")
        except OSError as error:
            self.notify(str(error))
            return
        dialog = QDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(f"{PRODUCT} · Legal information")
        dialog.resize(780, 520)
        viewer = QTextBrowser()
        viewer.document().setBaseUrl(QUrl.fromLocalFile(str(notices)))
        viewer.setOpenExternalLinks(True)
        viewer.setMarkdown(text)
        layout = QVBoxLayout(dialog)
        layout.addWidget(viewer)
        layout.addWidget(button("Close", dialog.close))
        dialog.open()

    def safe_tick(self):
        try:
            self.tick()
        except Exception as error:
            self.stop_all()
            self.notify(f"AirControl stopped after an error. {error}")

    def tick(self):
        now = monotonic()
        if self.controller.state != State.ACTIVE and (self.output.buttons or self.output.keys):
            if self.output.release():
                self.controller.commands.error = ""
        snapshot = self.camera.snapshot if self.camera and not self.camera.stop.is_set() else None
        if snapshot and now - snapshot.timestamp >= STALE_AFTER:
            snapshot = None
        if self.camera and self.camera.error and self.controller.state != State.DISABLED:
            self.stop_all()
            self.notify(self.camera.error)
        if now - self.last_foreground >= .4:
            target = self.profiles[self.selected]
            if self.settings["auto_profiles"] and self.controller.state != State.TRAINING:
                exe = self.output.foreground_exe()
                if exe:
                    target = next((profile for profile in self.profiles.values()
                                   if profile["enabled"] and profile["foreground"] == exe), target)
            if self.title not in {"Application Profiles", "Gesture Studio", "Windows Controls", "Automation Studio"}:
                self.set_profile(target)
            self.last_foreground = now
        lead, other = self.controller.select_hands(snapshot, self.settings) if snapshot else (None, None)
        fresh = bool(snapshot and self.last_frame != snapshot.timestamp)
        self.train_frame(snapshot, lead, other, now, fresh)
        self.controller.tick(snapshot, self.settings, self.profile, now)
        if self.controller.commands.error and self.controller.state == State.ACTIVE:
            self.controller.state_to(State.STANDBY, self.controller.commands.error)
        self.keyboard.tick(bool(lead and self.controller.state == State.ACTIVE and self.controller.gesture.armed
                                and not self.controller.commands.pending and not self.controller.commands.steps))
        if fresh:
            self.last_frame = snapshot.timestamp
            if self.page.preview:
                self.update_preview(snapshot)
        if now - self.last_render >= .135:
            self.refresh(snapshot, lead)
            self.last_render = now
        if snapshot and now - self.last_chart >= 1:
            self.last_chart = now
            self.rates.append((snapshot.camera_fps, snapshot.inference_fps))
            if self.page.chart:
                self.page.chart.values = list(self.rates)
                self.page.chart.update()

    def update_preview(self, snapshot):
        bounds = self.settings["bounds"] if self.title == "Camera Calibration" else None
        message = "Waiting for camera frames" if self.controller.state != State.DISABLED else "Camera disabled"
        self.page.preview.show_snapshot(snapshot, self.settings["skeleton"], message, bounds)

    def refresh(self, snapshot=None, lead=None):
        state = self.controller.state
        camera_on = state != State.DISABLED
        active = state == State.ACTIVE
        self.status.setText(f"●  Camera on  ·  {state}" if camera_on else "○  Camera off")
        self.camera_button.setText("Stop camera" if camera_on else "Start camera")
        self.active_button.setText("Pause commands" if active else "Activate commands")
        self.active_button.setEnabled(bool(self.hotkey) and self.title not in EDIT_PAGES
                                      and state in {State.ACTIVE, State.STANDBY})
        hints = self.controller.notice
        if active:
            dominant = self.settings["dominant"].lower()
            if lead is None:
                hints = f"Show your {dominant} hand in full view to arm gestures."
            elif self.controller.gesture.armed:
                hints = f"Gestures armed · {lead.side} hand · Emergency stop {self.hotkey_name}"
            else:
                hints = f"Hold your {dominant} hand open or point to arm gestures."
        if monotonic() < self.notice_expires:
            hints = self.notice
        self.info.setText(hints or ("Emergency stop unavailable. Restart after releasing the shortcut."
                                    if not self.hotkey else f"Emergency stop  {self.hotkey_name}  ·  {self.profile['name']} profile"))
        commands = self.controller.commands
        pending = commands.pending
        self.confirm_panel.setVisible(pending is not None)
        if pending:
            if not self.isVisible() or self.isMinimized():
                self.showNormal()
            request = pending[1]
            summary = "\n".join(f"{step['kind']} · {step['value']}" +
                                (f" · {step['foreground']}" if step["foreground"] else "")
                                for step in request.steps)
            self.confirm_text.setText(f"Confirm {request.label} using the mouse or keyboard.\n{summary}")
        self.tray.setToolTip(f"{PRODUCT} · {state}")
        gesture = lead.pose(self.controller.gesture.primary.pose) if lead else "—"
        recognized = self.controller.recognized
        if recognized and monotonic() < recognized[2]:
            gesture = recognized[0] + (f" · {recognized[1]:.0%}" if recognized[1] is not None else "")
        if self.page:
            values = {
                "Dashboard state": f"{state.upper()}  /  {self.profile['name'].upper()}" if camera_on else "CAMERA OFF",
                "Camera FPS": f"{snapshot.camera_fps:.1f}" if snapshot else "—",
                "Inference FPS": f"{snapshot.inference_fps:.1f}" if snapshot else "—",
                "Processing time": f"{snapshot.inference_ms:.1f} ms" if snapshot else "—",
                "Pipeline age": f"{snapshot.pipeline_ms:.1f} ms" if snapshot else "—",
                "Input latency": f"{commands.latency:.0f} ms" if active and commands.latency is not None else "—",
                "Gesture": gesture, "Handedness confidence": f"{lead.confidence:.0%}" if lead else "—",
                "Last action": commands.last or "—", "Tracking status": (
                    "Tracking" if lead else "Searching" if camera_on else "Off"),
                "Dropped frames": str(snapshot.dropped) if snapshot else "—",
            }
            for name, widget in self.page.metrics.items():
                widget.setText(values[name])
            if hasattr(self.page, "hero_button"):
                self.page.hero_button.setText("Stop camera" if camera_on else "Start camera")
                self.page.window_controls.setVisible(self.profile["mode"] == "Desktop")
                self.page.window_controls.setEnabled(self.profile["enabled"])
            if self.page.preview and (snapshot is None or self.page.preview.image is None):
                self.update_preview(snapshot)
            if self.page.capture_status:
                self.page.capture_status.setText(self.lesson_message)
        self.overlay.setVisible(self.settings["overlay"])
        if self.settings["overlay"]:
            amount = f" · {lead.confidence:.0%}" if lead else ""
            self.overlay_label.setText(f"{self.profile['mode']}  ·  {state}\n" +
                                       (f"Confirm {pending[1].label}" if pending else f"{gesture}{amount}"))
            self.overlay.setWindowOpacity(self.settings["opacity"] / 100)
            scale = self.settings["overlay_size"] / 100
            landmarks = self.settings["overlay_landmarks"]
            self.overlay_landmarks.setVisible(landmarks)
            if landmarks:
                self.overlay_landmarks.hands = snapshot.hands if snapshot else ()
                self.overlay_landmarks.update()
            self.overlay.resize(round(240 * scale), round((166 if landmarks else 80) * scale))
            area = self.screen().availableGeometry()
            position = self.settings["overlay_position"]
            x = area.left() + 14 if position.endswith("left") else area.right() - self.overlay.width() - 14
            y = area.top() + 14 if position.startswith("Top") else area.bottom() - self.overlay.height() - 14
            self.overlay.move(x, y)

    def quit_app(self):
        self.stop_all()
        QApplication.instance().quit()

    def closeEvent(self, event):
        if self.settings["tray"] and self.tray.isVisible():
            self.stop_all()
            self.hide()
            event.ignore()
        else:
            self.quit_app()
            event.accept()

    def cleanup(self):
        self.timer.stop()
        self.stop_all()
        if self.hotkey:
            self.output.unregister(int(self.winId()), HOTKEY_ID)
        if self.camera:
            for worker in self.camera.workers:
                if worker.ident is not None:
                    worker.join(.2)
        self.store.db.close()


def main():
    parser = ArgumentParser(prog=PRODUCT)
    parser.add_argument("--data-directory", type=Path)
    parser.add_argument("--capture-ui", type=Path)
    parser.add_argument("--self-test", type=Path, metavar="RESULT")
    parser.add_argument("--no-native-test", action="store_true", help="Skip the Win32 hotkey test in headless CI.")
    args = parser.parse_args()
    c.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication([PRODUCT])
    app.setOrganizationName("KAASHIFY")
    app.setApplicationName(PRODUCT)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(str(ASSETS / "icon.ico")))
    directory = args.data_directory or Path(os.environ["LOCALAPPDATA"]) / "KAASHIFY" / "AirControl"
    directory.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(directory / "running.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, PRODUCT, "AirControl is already running for this data directory.")
        return 1
    window = MainWindow(directory)
    app.aboutToQuit.connect(window.cleanup)
    window.show()

    if args.capture_ui or args.self_test:
        def smoke():
            try:
                if args.capture_ui:
                    args.capture_ui.mkdir(parents=True, exist_ok=True)
                    for title, _ in NAVIGATION:
                        window.navigate(title)
                        app.processEvents()
                        if title in {"Dashboard", "Live Tracking", "Gesture Studio", "Automation Studio",
                                     "Performance Analytics", "Settings", "Virtual Keyboard", "About", "Gesture Library"}:
                            filename = args.capture_ui / f"{title.lower().replace(' ', '-')}.png"
                            if not window.grab().save(str(filename)):
                                raise OSError(f"Unable to save {title} screenshot.")
                    window.navigate("Dashboard")
                    original = window.settings["theme"]
                    window.settings["theme"] = "Light"
                    window.apply_theme()
                    app.processEvents()
                    if not window.grab().save(str(args.capture_ui / "dashboard-light.png")):
                        raise OSError("Unable to save the light theme screenshot.")
                    window.settings["theme"] = original
                    window.apply_theme()
                    window.toggle_keyboard()
                    app.processEvents()
                    if not window.keyboard.grab().save(str(args.capture_ui / "floating-keyboard.png")):
                        raise OSError("Unable to save the floating keyboard screenshot.")
                    window.toggle_keyboard()
                if args.self_test:
                    import numpy as np
                    icons = (app.windowIcon(), window.windowIcon(), window.keyboard.windowIcon(),
                             window.overlay.windowIcon(), window.tray.icon())
                    if any(icon.pixmap(32, 32).isNull() for icon in icons):
                        raise OSError("Missing KAASHIFY application icon.")
                    result = "Native hotkey test skipped in headless mode."
                    if not args.no_native_test:
                        if not window.hotkey:
                            raise OSError(f"None of the global emergency shortcuts registered: {[x[0] for x in HOTKEYS]}.")
                        window.controller.state = State.ACTIVE
                        if not window.output.user.PostMessageW(wintypes.HWND(int(window.winId())), 0x0312, HOTKEY_ID, 0):
                            raise OSError("Could not post an emergency-stop message.")
                        app.processEvents()
                        if window.controller.state == State.ACTIVE:
                            raise OSError("The emergency-stop message did not pause commands.")
                        result = f"{window.hotkey} registered and emergency-stop event passed."
                    tracker = Tracker()
                    try:
                        tracker.infer(np.zeros((240, 320, 3), dtype=np.uint8), monotonic())
                    finally:
                        tracker.close()
                    args.self_test.write_text(f"Qt window and CPU model initialized. {result} "
                                              "Camera stayed off.\n", encoding="utf-8")
                app.exit(0)
            except Exception as error:
                if args.self_test:
                    args.self_test.write_text(str(error), encoding="utf-8")
                app.exit(1)
        QTimer.singleShot(150, smoke)
    return app.exec()
