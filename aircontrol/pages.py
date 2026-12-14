"""AirControl desktop pages and profile editors."""

from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QMessageBox, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from . import BYLINE, COPYRIGHT, PRODUCT, TAGLINE, VERSION
from .gestures import SHORTCUT_GESTURES
from .profiles import MODES, MOUSE_ACTIONS, foreground_value, name_value, validate_step
from .visuals import ASSETS, Preview, RateChart, card, label
from .windows import ACTIONS


NAVIGATION = (
    ("Dashboard", "⌂"), ("Live Tracking", "◎"), ("Gesture Library", "◇"), ("Gesture Studio", "✦"),
    ("Windows Controls", "⊞"), ("Automation Studio", "≡"), ("Application Profiles", "▤"),
    ("Virtual Keyboard", "⌨"), ("Camera Calibration", "◉"), ("Performance Analytics", "∿"),
    ("Settings", "⚙"), ("Privacy and Security", "◈"), ("About", "ⓘ"),
)


def button(value, handler, primary=False):
    widget = QPushButton(value)
    widget.setProperty("primary", primary)
    widget.clicked.connect(handler)
    return widget


def combo(values, selected=None):
    widget = QComboBox()
    widget.addItems(values)
    if selected is not None:
        widget.setCurrentText(selected)
    return widget


def line(value="", hint=""):
    widget = QLineEdit(value)
    widget.setPlaceholderText(hint)
    return widget


def checkbox(value, checked):
    widget = QCheckBox(value)
    widget.setChecked(checked)
    return widget


def spin(value, minimum, maximum, step=1, suffix=""):
    widget = QSpinBox() if type(step) is int else QDoubleSpinBox()
    widget.setRange(minimum, maximum)
    widget.setValue(value)
    widget.setSingleStep(step)
    widget.setSuffix(suffix)
    return widget


def row(*widgets, stretch=True):
    layout = QHBoxLayout()
    layout.setSpacing(9)
    for widget in widgets:
        layout.addWidget(widget)
    if stretch:
        layout.addStretch()
    return layout


class Page(QWidget):
    def __init__(self, app, title):
        super().__init__()
        self.app = app
        self.setObjectName("Page")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(27, 20, 27, 25)
        self.layout.setSpacing(14)
        self.metrics = {}
        self.preview = self.chart = self.capture_status = None
        self.layout.addWidget(label(title, "Heading"))
        getattr(self, title.lower().replace(" ", "_"))()
        self.layout.addStretch()

    def note(self, text):
        self.layout.addWidget(label(text, "Muted", True))

    def add_card(self, title=None):
        frame, layout = card(title)
        self.layout.addWidget(frame)
        return layout

    def metric_cards(self, titles):
        grid = QGridLayout()
        grid.setSpacing(10)
        for index, title in enumerate(titles):
            frame, layout = card()
            layout.addWidget(label(title, "Caption"))
            value = label("—", "Metric", wrap=title in {"Gesture", "Last action"})
            value.setAccessibleName(title)
            layout.addWidget(value)
            self.metrics[title] = value
            grid.addWidget(frame, index // 3, index % 3)
        self.layout.addLayout(grid)

    def dashboard(self):
        hero = self.add_card()
        columns = QHBoxLayout()
        welcome = QVBoxLayout()
        welcome.setSpacing(8)
        self.metrics["Dashboard state"] = label("CAMERA OFF", "State")
        welcome.addWidget(self.metrics["Dashboard state"])
        welcome.addWidget(label(TAGLINE, "HeroTitle", True))
        welcome.addWidget(label("Point to move the cursor, pinch to click, and use your other hand for shortcuts.",
                                "Muted", True))
        self.hero_button = button("Start camera", self.app.toggle_camera, True)
        welcome.addLayout(row(self.hero_button, button("View gestures", lambda: self.app.navigate("Gesture Library"))))
        columns.addLayout(welcome, 3)
        self.artwork = Preview(True)
        self.artwork.theme = self.app.settings["theme"]
        columns.addWidget(self.artwork, 2)
        hero.addLayout(columns)
        self.metric_cards(("Camera FPS", "Inference FPS", "Input latency"))
        controls = self.add_card("Quick controls")
        controls.addLayout(row(button("Camera calibration", lambda: self.app.navigate("Camera Calibration")),
                               button("Choose profile", lambda: self.app.navigate("Application Profiles")),
                               button("Open virtual keyboard", self.app.toggle_keyboard)))
        self.window_controls = QWidget()
        flick = self.setting_widget("window_gestures", "Window gestures")
        tip = label("Hold a fist to shrink the window. Throw left or right to maximize on the next display. Flick up to restore.", "Muted", True)
        controls_row = row(flick, tip, stretch=False)
        controls_row.setStretch(1, 1)
        controls_row.setSpacing(20)
        controls_row.setContentsMargins(0, 4, 0, 0)
        self.window_controls.setLayout(controls_row)
        controls.addWidget(self.window_controls)
        self.note(f"Press {self.app.hotkey_name} to pause commands and release held input." if self.app.hotkey
                  else "Activation requires a global emergency shortcut. Close any app using it and restart AirControl.")
        self.layout.addWidget(label(f"{BYLINE}   ·   {COPYRIGHT}", "Caption", True))

    def tracking_view(self, title, height=280):
        layout = self.add_card(title)
        self.preview = Preview()
        self.preview.setMinimumHeight(height)
        self.preview.theme = self.app.settings["theme"]
        layout.addWidget(self.preview)

    def live_tracking(self):
        self.tracking_view("Camera preview", 320)
        self.layout.addLayout(row(button("Start / stop camera", self.app.toggle_camera),
                                  self.setting_widget("skeleton", "Show landmark skeleton")))
        self.metric_cards(("Gesture", "Handedness confidence", "Last action",
                           "Camera FPS", "Processing time", "Tracking status"))
        self.note("Indigo landmarks indicate the right hand. Green landmarks indicate the left hand.")

    def gesture_library(self):
        entries = (
            ("Point with index finger", "Move the pointer. Keep your other fingers curled."),
            ("Thumb + index", "Tap for left-click. Hold to drag, then open the pinch to release."),
            ("Thumb + middle / ring / pinky", "Right-click / middle-click / double-click."),
            ("Index + middle extended", "Move your hand vertically or horizontally to scroll."),
            ("Grab window", "Enable Window gestures on the Desktop dashboard. Hold a fist for a third of a second to shrink the active window. Open in place to leave it small."),
            ("Throw window", "Open as you throw left or right, or flick an open palm later. The grabbed window maximizes on the next display. At the outer edge it stays put."),
            ("Restore window", "Open as you lift or flick up later to restore the grabbed window on its current display."),
            ("Move window", "Without a grab, flick an open palm left or right to move the active window one display over."),
            ("Off-hand palm", "Hold while pointing for precision. Swipe for profile shortcuts."),
            ("Both palms", "Spread or close to zoom. Move both sideways or up to snap or maximize in Desktop mode."),
        )
        section = self.add_card("Pointer and navigation")
        for title, description in entries:
            section.addWidget(label(title, "State"))
            section.addWidget(label(description, "Muted", True))
        current = self.add_card(f"{self.app.profile['name']} bindings")
        mappings = self.app.profile["bindings"]
        current.addWidget(label("\n".join(f"{name}   →   {action.split(': ', 1)[1]}"
                                           for name, action in mappings.items()) or "No gesture bindings yet.", wrap=True))
        current.addWidget(button("Edit bindings", lambda: self.app.navigate("Windows Controls")))

    def gesture_studio(self):
        self.note("Record examples with slightly different hand angles. Add background movements to test for mistaken matches.")
        self.tracking_view("Training preview", 215)
        editor = self.add_card("Gesture model")
        names = list(self.app.profile["models"])
        saved = combo(("(New gesture)", *names))
        name = line(self.app.lesson["name"], "Gesture name")
        kind = combo(("Static", "Dynamic"), self.app.lesson["kind"])
        threshold = spin(self.app.lesson["threshold"], .5, .999, .01)
        threshold.setDecimals(3)
        target = combo(("(Unassigned)", *(f"Action: {action}" for action in ACTIONS),
                        *(f"Macro: {name}" for name in self.app.profile["macros"])), self.app.lesson["target"])
        self.capture_status = label(self.app.lesson_message, "State", True)
        form = QFormLayout()
        for caption, widget in (("Saved gesture", saved), ("Name", name), ("Type", kind),
                                ("Similarity threshold", threshold), ("Assigned command", target)):
            form.addRow(caption, widget)
        editor.addLayout(form)
        editor.addWidget(self.capture_status)

        def load(value):
            self.app.load_lesson(value)
            self.app.open_page("Gesture Studio")

        def switch_kind(value):
            self.app.lesson["kind"] = value
            self.app.lesson["examples"].clear()
            self.app.lesson["negatives"].clear()
            self.app.lesson_message = "Gesture type changed. Record new samples."

        saved.currentTextChanged.connect(load)
        name.textChanged.connect(lambda value: self.app.lesson.update(name=value))
        threshold.valueChanged.connect(lambda value: self.app.lesson.update(threshold=value))
        target.currentTextChanged.connect(lambda value: self.app.lesson.update(target=value))
        kind.currentTextChanged.connect(switch_kind)
        editor.addLayout(row(button("Record example", lambda: self.app.start_capture(False), True),
                             button("Record background", lambda: self.app.start_capture(True)),
                             button("Train and test", self.app.test_lesson),
                             button("Save gesture", self.app.save_lesson)))

    def windows_controls(self):
        self.note("Assign recognized shortcuts in the active profile. Locking and screenshots require confirmation.")
        box = self.add_card(f"Gesture bindings · {self.app.profile['name']}")
        triggers = (*SHORTCUT_GESTURES, *(f"Custom: {name}" for name in self.app.profile["models"]))
        choices = ("(Unassigned)", *(f"Action: {name}" for name in ACTIONS),
                   *(f"Macro: {name}" for name in self.app.profile["macros"]))
        trigger = combo(triggers)
        command = combo(choices)
        form = QFormLayout()
        form.addRow("Gesture", trigger)
        form.addRow("Command", command)
        box.addLayout(form)
        existing = QListWidget()
        existing.setMinimumHeight(132)
        box.addWidget(existing)

        def selection():
            command.setCurrentText(self.app.profile["bindings"].get(trigger.currentText(), "(Unassigned)"))

        def refresh():
            existing.clear()
            existing.addItems([f"{key}    →    {value}" for key, value in self.app.profile["bindings"].items()])
            selection()

        def bind():
            profile = deepcopy(self.app.profile)
            if command.currentIndex() == 0:
                profile["bindings"].pop(trigger.currentText(), None)
            else:
                profile["bindings"][trigger.currentText()] = command.currentText()
            self.app.save_profile(profile)
            refresh()

        trigger.currentTextChanged.connect(selection)
        existing.itemClicked.connect(lambda item: trigger.setCurrentText(item.text().split("    →    ")[0]))
        box.addLayout(row(button("Save binding", lambda: self.app.guard(bind), True)))
        refresh()

    def automation_studio(self):
        self.note("Sequence Windows actions, keyboard shortcuts, mouse actions, applications and websites. Each step can check the foreground app.")
        box = self.add_card("Macro builder")
        names = combo(("(New macro)", *self.app.profile["macros"]))
        name = line(hint="Macro name")
        confirm = checkbox("Require confirmation", True)
        steps = []
        items = QListWidget()
        items.setMinimumHeight(125)
        items.setAccessibleName("Macro steps")
        kind = combo(("Action", "Mouse", "Shortcut", "Application", "Website"))
        action = combo(ACTIONS)
        value = line(hint="Ctrl+Shift+S")
        delay = spin(0, 0, 10000, 50, " ms")
        condition = line(hint="Optional executable, e.g. notepad.exe")

        def browse():
            path, _ = QFileDialog.getOpenFileName(self, "Choose a Windows executable", "", "Programs (*.exe)")
            if path:
                value.setText(str(Path(path)))

        choose = button("Browse", browse)
        value_row = QWidget()
        value_row.setLayout(row(action, value, choose, stretch=False))
        value_row.layout().setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        for caption, widget in (("Saved macro", names), ("Name", name), ("Step type", kind),
                                ("Command", value_row), ("Delay before step", delay), ("Only when app is open", condition)):
            form.addRow(caption, widget)
        box.addLayout(form)
        box.addWidget(confirm)
        box.addWidget(items)

        def step_type():
            choice = kind.currentText()
            uses_choices = choice in {"Action", "Mouse"}
            action.setVisible(uses_choices)
            value.setVisible(not uses_choices)
            choose.setVisible(choice == "Application")
            if uses_choices:
                action.clear()
                action.addItems(ACTIONS if choice == "Action" else MOUSE_ACTIONS)
            value.setPlaceholderText({"Shortcut": "Ctrl+Shift+S", "Website": "https://example.com",
                                      "Application": r"C:\Path\Program.exe"}.get(choice, ""))

        def refresh(selected=-1):
            items.clear()
            items.addItems([f"{step['delay']} ms  ·  {step['kind']}  ·  {step['value']}"
                            + (f"  ·  {step['foreground']}" if step["foreground"] else "") for step in steps])
            items.setCurrentRow(selected)

        def load(value_name):
            macro = self.app.profile["macros"].get(value_name, {"confirm": True, "steps": []})
            name.setText(value_name if macro["steps"] else "")
            confirm.setChecked(macro["confirm"])
            steps[:] = deepcopy(macro["steps"])
            refresh()

        def choose_step(index):
            if index >= 0:
                step = steps[index]
                kind.setCurrentText(step["kind"])
                (action.setCurrentText if step["kind"] in {"Action", "Mouse"} else value.setText)(step["value"])
                delay.setValue(step["delay"])
                condition.setText(step["foreground"])

        def edit(replace=False):
            index = items.currentRow()
            if replace and index < 0:
                raise ValueError("Select a step to replace.")
            if not replace and len(steps) >= 16:
                raise ValueError("A macro can have up to 16 steps.")
            entry = validate_step({"kind": kind.currentText(),
                                   "value": action.currentText() if kind.currentText() in {"Action", "Mouse"} else value.text(),
                                   "delay": delay.value(), "foreground": condition.text()})
            if replace:
                steps[index] = entry
            else:
                steps.append(entry)
                index = len(steps) - 1
            refresh(index)

        def move(direction):
            index = items.currentRow()
            if 0 <= index < len(steps) and 0 <= index + direction < len(steps):
                steps[index], steps[index + direction] = steps[index + direction], steps[index]
                refresh(index + direction)

        def remove():
            if items.currentRow() >= 0:
                del steps[items.currentRow()]
                refresh()

        def save():
            title = name_value(name.text())
            profile = deepcopy(self.app.profile)
            profile["macros"][title] = {"confirm": confirm.isChecked(), "steps": steps}
            self.app.save_profile(profile)
            if names.findText(title) < 0:
                names.addItem(title)
            names.setCurrentText(title)
            load(title)

        kind.currentTextChanged.connect(step_type)
        names.currentTextChanged.connect(load)
        items.currentRowChanged.connect(choose_step)
        step_type()
        box.addLayout(row(button("Add step", lambda: self.app.guard(edit), True),
                          button("Replace step", lambda: self.app.guard(lambda: edit(True))),
                          button("Up", lambda: move(-1)), button("Down", lambda: move(1)),
                          button("Remove", remove)))
        box.addLayout(row(button("Save macro", lambda: self.app.guard(save)),
                          button("Assign a gesture", lambda: self.app.navigate("Windows Controls"))))

    def application_profiles(self):
        self.note("Choose a profile for each mode or switch automatically when its foreground application matches.")
        box = self.add_card("Profile settings")
        profiles = combo(self.app.profiles, self.app.profile["name"])
        foreground = line(self.app.profile["foreground"], "e.g. powerpnt.exe")
        enabled = checkbox("Enable gesture mappings in this profile", self.app.profile["enabled"])
        mode = combo(MODES, self.app.profile["mode"])
        form = QFormLayout()
        form.addRow("Profile", profiles)
        form.addRow("Operating mode", mode)
        form.addRow("Foreground executable", foreground)
        box.addLayout(form)
        box.addWidget(enabled)
        box.addWidget(self.setting_widget("auto_profiles", "Switch profiles with the foreground app"))

        def save():
            profile = deepcopy(self.app.profiles[profiles.currentText()])
            profile.update(enabled=enabled.isChecked(), foreground=foreground_value(foreground.text()),
                           mode=mode.currentText())
            self.app.save_profile(profile)

        def new():
            name, accepted = QInputDialog.getText(self, "New profile", "Profile name")
            if accepted:
                self.app.create_profile(name, mode.currentText())
                self.app.open_page("Application Profiles")

        def delete():
            name = profiles.currentText()
            if name in MODES:
                raise ValueError("The six default profiles cannot be deleted.")
            if QMessageBox.question(self, "Delete profile", f"Delete {name} and its local gesture templates?") == QMessageBox.StandardButton.Yes:
                self.app.delete_profile(name)

        profiles.currentTextChanged.connect(self.app.select_profile)
        box.addLayout(row(button("Save profile", lambda: self.app.guard(save), True),
                          button("New profile", lambda: self.app.guard(new)),
                          button("Delete", lambda: self.app.guard(delete))))
        box.addLayout(row(button("Import profile", self.app.import_profile),
                          button("Export profile", self.app.export_profile)))

    def virtual_keyboard(self):
        self.note("Place the cursor in the target application first. The floating keyboard sends keys to the foreground window.")
        box = self.add_card("On-screen keyboard")
        box.addWidget(label("Point at a key and pinch to select it. Turn on dwell to select by holding the pointer over a key.", wrap=True))
        form = QFormLayout()
        form.addRow("Keyboard size", self.setting_widget("keyboard_size", arguments=(75, 130, 5, " %")))
        form.addRow("Position", self.setting_widget("keyboard_position",
                                                    choices=("Bottom center", "Top center", "Bottom left", "Bottom right")))
        form.addRow("Dwell time (0 = off)", self.setting_widget("dwell", arguments=(0, 2000, 100, " ms")))
        box.addLayout(form)
        box.addLayout(row(button("Show / hide keyboard", self.app.toggle_keyboard, True)))

    def camera_calibration(self):
        self.note("Sweep your pointing fingertip across a comfortable rectangle. AirControl uses the recorded range to map the pointer.")
        self.tracking_view("Pointer range", 245)
        box = self.add_card("Camera and range")
        form = QFormLayout()
        form.addRow("Camera index", self.setting_widget("camera", arguments=(0, 15)))
        form.addRow("Capture resolution", self.setting_widget("resolution", choices=("640 × 480", "1280 × 720")))
        form.addRow("Requested camera rate", self.setting_widget("fps", arguments=(15, 60, 5, " FPS")))
        form.addRow("Pointer destination", self.setting_widget("screen", choices=self.app.display_choices()))
        box.addLayout(form)
        box.addWidget(self.setting_widget("low_light", "Enhance low-light contrast"))
        box.addWidget(self.setting_widget("adaptive", "Adapt processing resolution"))
        box.addLayout(row(button("Calibrate for 4 seconds", self.app.start_calibration, True),
                          button("Restore default range", self.app.reset_calibration)))

    def performance_analytics(self):
        self.metric_cards(("Camera FPS", "Inference FPS", "Processing time", "Pipeline age",
                           "Input latency", "Dropped frames"))
        box = self.add_card("Rates over time")
        self.chart = RateChart()
        self.chart.theme = self.app.settings["theme"]
        box.addWidget(self.chart)
        self.note("Input latency runs from frame arrival to the Windows input call. Camera sensor and display delay are outside this measurement.")

    def setting_widget(self, key, text="", choices=(), arguments=()):
        current = self.app.settings[key]
        if choices:
            widget = combo(choices, current)
            widget.currentTextChanged.connect(lambda value: self.app.set_setting(key, value))
        elif isinstance(current, bool):
            widget = checkbox(text, current)
            widget.toggled.connect(lambda value: self.app.set_setting(key, value))
        else:
            widget = spin(current, *arguments)
            widget.setKeyboardTracking(False)
            widget.valueChanged.connect(lambda value: self.app.set_setting(key, value))
        return widget

    def settings(self):
        tracking = self.add_card("Gesture timing")
        form = QFormLayout()
        for caption, key, choices, spec in (
            ("Dominant hand", "dominant", ("Right", "Left"), ()),
            ("Minimum handedness score", "confidence", (), (.5, .99, .01)),
            ("Confirmation time", "confirm_ms", (), (50, 400, 10, " ms")),
            ("Drag threshold", "drag_ms", (), (250, 1500, 25, " ms")),
            ("Pointer acceleration", "acceleration", (), (.55, 2.2, .05)),
            ("Scroll sensitivity", "scroll_speed", (), (.4, 2.5, .1)),
        ):
            form.addRow(caption, self.setting_widget(key, choices=choices, arguments=spec))
        tracking.addLayout(form)
        for key, text in (("two_hands", "Enable two-hand shortcuts"), ("precision", "Always use precision pointer mode"),
                          ("gaming_pointer", "Enable gesture pointer in Gaming mode"),
                          ("skeleton", "Show live tracking skeleton")):
            tracking.addWidget(self.setting_widget(key, text))
        appearance = self.add_card("Appearance and background operation")
        form = QFormLayout()
        form.addRow("Theme", self.setting_widget("theme", choices=("Dark", "Light")))
        form.addRow("Overlay opacity", self.setting_widget("opacity", arguments=(35, 100, 5, " %")))
        form.addRow("Overlay size", self.setting_widget("overlay_size", arguments=(75, 140, 5, " %")))
        form.addRow("Overlay position", self.setting_widget("overlay_position",
                    choices=("Top right", "Top left", "Bottom right", "Bottom left")))
        appearance.addLayout(form)
        for key, text in (("overlay", "Show floating status overlay"),
                          ("overlay_landmarks", "Show landmarks on the floating overlay"), ("tray", "Enable tray operation"),
                          ("startup", "Start with Windows")):
            appearance.addWidget(self.setting_widget(key, text))

    def privacy_and_security(self):
        security = self.add_card("Camera and control")
        security.addWidget(label("AirControl processes camera frames in memory on this PC. It stores settings and derived training landmarks in a local SQLite database.", wrap=True))
        security.addWidget(label("Windows controls desktop-app camera access. Camera state stays visible in the header and in the optional tray icon.", wrap=True))
        security.addLayout(row(button("Windows camera permissions", self.app.camera_permissions),
                               button("Stop camera and commands", self.app.stop_all)))
        data = self.add_card("Local profiles")
        data.addWidget(label(str(self.app.data_directory), "Muted", True))
        data.addWidget(label("Imported profiles keep commands disabled until you review and enable them. Review their bindings and macro steps in the profile editors.", wrap=True))
        data.addWidget(label(f"Global emergency stop  ·  {self.app.hotkey_name}", "State"))

    def about(self):
        box = self.add_card()
        wordmark = label("", "Logo")
        wordmark.setAccessibleName("KAASHIFY")
        wordmark.setPixmap(QPixmap(str(ASSETS / "kaashify-wordmark.png")).scaledToWidth(
            370, Qt.TransformationMode.SmoothTransformation))
        wordmark.setScaledContents(True)
        wordmark.setFixedSize(193, 76)
        box.addWidget(wordmark)
        box.addWidget(label(PRODUCT, "Section"))
        box.addWidget(label(TAGLINE, "HeroTitle"))
        box.addWidget(label(f"Version {VERSION}  ·  Windows x64", "State"))
        box.addWidget(label(f"{BYLINE}   ·   {COPYRIGHT}", "Muted", True))
        legal = self.add_card("Legal information")
        legal.addWidget(label("Original code under Apache License 2.0. This application uses Qt and Qt for Python under LGPL v3.", wrap=True))
        legal.addLayout(row(button("Open third-party notices", self.app.open_notices)))
