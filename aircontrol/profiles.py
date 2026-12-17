"""SQLite settings and versioned, bounded JSON profile interchange."""

import json
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import tempfile
from urllib.parse import urlsplit

from .gestures import SHORTCUT_GESTURES
from .training import validate_model
from .windows import ACTIONS, SENSITIVE, keycodes

MODES = ("Desktop", "Media", "Presentation", "Gaming", "Accessibility", "Custom")
DEFAULTS = {
    "mode": "Desktop", "selected_profile": "", "dominant": "Right", "two_hands": True, "precision": False,
    "confidence": .68, "confirm_ms": 95, "drag_ms": 475, "acceleration": 1.0,
    "scroll_speed": 1.0, "bounds": [.16, .13, .84, .87], "screen": "All displays",
    "camera": 0, "resolution": "640 × 480", "fps": 30, "adaptive": True,
    "low_light": False, "skeleton": True, "overlay": False, "opacity": 80,
    "overlay_position": "Top right", "overlay_size": 100, "overlay_landmarks": False, "theme": "Dark",
    "tray": False, "startup": False, "auto_profiles": False, "window_gestures": False,
    "pinch_ratio": .27, "smoothing": 1., "advanced_windows": False, "window_layout": "Halves",
    "keyboard_size": 100, "keyboard_position": "Bottom center", "dwell": 0, "gaming_pointer": False,
}
DEFAULT_MAPPINGS = {
    "Desktop": {
        "Swipe left": "Previous desktop", "Swipe right": "Next desktop",
        "Swipe up": "Task View", "Hands apart": "Zoom in", "Hands together": "Zoom out",
        "Hands up": "Maximize window", "Hands left": "Snap left", "Hands right": "Snap right",
    },
    "Media": {
        "Off-hand pinch": "Play or pause", "Off-hand fist": "Mute",
        "Swipe right": "Next track", "Swipe left": "Previous track",
        "Swipe up": "Volume up", "Swipe down": "Volume down",
    },
    "Presentation": {
        "Swipe left": "Previous slide", "Swipe right": "Next slide",
        "Off-hand pinch": "Start presentation", "Off-hand fist": "End presentation",
        "Off-hand peace": "Presentation pointer",
    },
    "Gaming": {}, "Accessibility": {}, "Custom": {},
}
PROFILE_LIMIT = 3 * 1024 * 1024
EXE = re.compile(r"[\w][\w .()\-]{0,117}\.exe", re.IGNORECASE)
MOUSE_ACTIONS = ("Left click", "Right click", "Middle click", "Double click", "Scroll up", "Scroll down")


def default_profile(mode):
    return {"name": mode, "mode": mode, "enabled": True, "foreground": "", "macros": {},
            "models": {}, "bindings": {name: f"Action: {action}"
                                       for name, action in DEFAULT_MAPPINGS[mode].items()}}


def name_value(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 64 or any(ord(x) < 32 for x in value):
        raise ValueError("Names must contain 1–64 printable characters.")
    return value.strip()


def foreground_value(value):
    if not isinstance(value, str) or (value and not EXE.fullmatch(value)):
        raise ValueError("Enter a foreground executable name, e.g. notepad.exe.")
    return value.casefold()


def unique_json_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Profile JSON contains duplicate fields.")
    return result


def validate_step(step):
    if not isinstance(step, dict):
        raise ValueError("Invalid macro step.")
    kind, value = step.get("kind"), step.get("value")
    delay = step.get("delay", 0)
    if type(delay) is not int or not 0 <= delay <= 10000:
        raise ValueError("Step delay must be 0–10000 ms.")
    if not isinstance(value, str) or len(value) > 1000 or any(ord(x) < 32 for x in value):
        raise ValueError("Invalid macro value.")
    condition = foreground_value(step.get("foreground", ""))
    if kind == "Action" and value in ACTIONS:
        pass
    elif kind == "Mouse" and value in MOUSE_ACTIONS:
        pass
    elif kind == "Shortcut":
        keycodes(value)
        value = value.upper().replace(" ", "")
    elif kind == "Website":
        url = urlsplit(value)
        if (url.scheme not in {"https", "http"} or not url.hostname or url.username is not None
                or "\\" in value or any(char.isspace() or ord(char) == 127 for char in value)):
            raise ValueError("Enter an HTTP or HTTPS URL with no embedded login.")
        _ = url.port
    elif kind == "Application":
        path = PureWindowsPath(value)
        if (not re.fullmatch(r"[a-zA-Z]:", path.drive) or not path.is_absolute()
                or path.suffix.casefold() != ".exe" or any(":" in part for part in path.parts[1:])):
            raise ValueError("Select an absolute local .exe path. Arguments and network paths are disabled.")
    else:
        raise ValueError("Unknown macro command.")
    return {"kind": kind, "value": value, "delay": delay, "foreground": condition}


def sensitive(step):
    if step["kind"] in {"Application", "Website"} or step["value"] in SENSITIVE:
        return True
    if step["kind"] == "Shortcut":
        keys = set(step["value"].split("+"))
        return bool("WIN" in keys or {"ALT", "F4"} <= keys or
                    {"CTRL", "ALT", "DELETE"} <= keys or {"SHIFT", "DELETE"} <= keys)
    return False


def validate_profile(data, imported=False):
    if not isinstance(data, dict) or data.get("mode") not in MODES:
        raise ValueError("Unknown operating mode.")
    name = name_value(data.get("name"))
    raw_macros = data.get("macros", {})
    raw_models = data.get("models", {})
    raw_bindings = data.get("bindings", {})
    for section, limit in ((raw_macros, 30), (raw_models, 12), (raw_bindings, 30)):
        if not isinstance(section, dict) or len(section) > limit:
            raise ValueError("Profile section exceeds its supported size.")
    macros = {}
    for label, macro in raw_macros.items():
        if not isinstance(macro, dict) or not isinstance(macro.get("steps"), list) or not 1 <= len(macro["steps"]) <= 16:
            raise ValueError("Macros require 1–16 steps.")
        steps = [validate_step(step) for step in macro["steps"]]
        macros[name_value(label)] = {
            "confirm": macro.get("confirm") is not False or any(sensitive(step) for step in steps),
            "steps": steps,
        }
    models = {}
    for label, model in raw_models.items():
        if not isinstance(model, dict):
            raise ValueError("Invalid custom gesture.")
        models[name_value(label)] = validate_model(model)
    sequences = data.get("sequences", {})
    if not isinstance(sequences, dict) or len(sequences) > 5:
        raise ValueError("Use up to five sequences.")
    pairs = set()
    for title, pair in sequences.items():
        if (name_value(title) != title or not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(part, str) and part in models for part in pair)
                or tuple(pair) in pairs or any(f"Custom: {part}" in raw_bindings for part in pair)):
            raise ValueError("Use a unique pair of unassigned saved gestures for each sequence.")
        pairs.add(tuple(pair))
    allowed = (*SHORTCUT_GESTURES, *(f"Custom: {label}" for label in models),
               *(f"Sequence: {title}" for title in sequences))
    targets = {*(f"Action: {action}" for action in ACTIONS), *(f"Macro: {label}" for label in macros)}
    bindings = {}
    for trigger, target in raw_bindings.items():
        if trigger not in allowed or not isinstance(target, str) or target not in targets:
            raise ValueError("Gesture binding refers to an unknown action or macro.")
        bindings[trigger] = target
    return {"name": name, "mode": data["mode"], "enabled": data.get("enabled") is True and not imported,
            "foreground": "" if imported else foreground_value(data.get("foreground", "")),
            "macros": macros, "models": models, "bindings": bindings, "sequences": sequences}


def without_samples(profile):
    return {**profile, "models": {}, "sequences": {},
            "bindings": {k: v for k, v in profile["bindings"].items() if k in SHORTCUT_GESTURES}}


RANGES = {"camera": (0, 15), "fps": (15, 60), "confidence": (.5, .99), "confirm_ms": (50, 400),
          "drag_ms": (250, 1500), "scroll_speed": (.4, 2.5), "acceleration": (.55, 2.2),
          "opacity": (35, 100), "overlay_size": (75, 140), "keyboard_size": (75, 130),
          "dwell": (0, 2000), "pinch_ratio": (.15, .4), "smoothing": (.5, 2.)}
CHOICES = {"mode": MODES, "dominant": ("Right", "Left"), "resolution": ("640 × 480", "1280 × 720"),
           "theme": ("Dark", "Light"), "window_layout": ("Halves", "Quarters"),
           "overlay_position": ("Top right", "Top left", "Bottom right", "Bottom left"),
           "keyboard_position": ("Bottom center", "Top center", "Bottom left", "Bottom right")}


def valid_setting(key, value):
    if key == "bounds":
        return (isinstance(value, list) and len(value) == 4 and
                all(type(v) in (int, float) and 0 <= v <= 1 for v in value)
                and min(value[2]-value[0], value[3]-value[1]) >= .18)
    if key not in DEFAULTS or type(value) is not type(DEFAULTS[key]):
        return False
    if key in RANGES:
        low, high = RANGES[key]
        return low <= value <= high
    return value in CHOICES[key] if key in CHOICES else not isinstance(value, str) or len(value) <= 128


class Store:
    def __init__(self, filename):
        filename = Path(filename)
        filename.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(filename)
        self.recovered = []
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS recovery (source TEXT, key TEXT, original BLOB);
            CREATE TABLE IF NOT EXISTS calibration (profile TEXT, camera INTEGER, data TEXT,
                                                   PRIMARY KEY(profile, camera));
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS profiles (name TEXT PRIMARY KEY, data TEXT NOT NULL);
        """)
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO profiles VALUES (?, ?)",
                                [(mode, json.dumps(default_profile(mode))) for mode in MODES])

    def settings(self):
        result = DEFAULTS.copy()
        for key, value in self.db.execute("SELECT key, value FROM settings"):
            if key in result:
                try:
                    decoded = json.loads(value)
                    if not valid_setting(key, decoded):
                        raise ValueError
                    result[key] = decoded
                except (ValueError, TypeError, RecursionError):
                    self.recover("setting", key, value)
                    self.put_setting(key, DEFAULTS[key])
        result["drag_ms"] = max(result["drag_ms"], result["confirm_ms"] + 100)
        if result["dwell"]:
            result["dwell"] = max(result["dwell"], 350)
        return result

    def recover(self, source, key, raw):
        with self.db:
            self.db.execute("INSERT INTO recovery VALUES (?,?,?)", (source, key, raw))
        self.recovered.append(f"{source} {key}")

    def calibration(self, name, camera):
        row = self.db.execute("SELECT data FROM calibration WHERE profile=? AND camera=?", (name, camera)).fetchone()
        if row:
            try:
                values = json.loads(row[0])
                if isinstance(values, dict) and all(k in {"bounds", "pinch_ratio", "smoothing", "acceleration"}
                                                    and valid_setting(k, v) for k, v in values.items()):
                    return values
            except (TypeError, ValueError, RecursionError):
                pass
            self.recover("calibration", name, row[0])
            self.save_calibration(name, camera, {})
        return {}

    def save_calibration(self, name, camera, values):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO calibration VALUES (?,?,?)", (name, camera, json.dumps(values)))

    def put_setting(self, key, value):
        if not valid_setting(key, value):
            raise ValueError(f"Invalid setting {key}.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps(value)))

    def profiles(self):
        profiles = {}
        for name, data in self.db.execute("SELECT name, data FROM profiles ORDER BY name COLLATE NOCASE").fetchall():
            try:
                profile = validate_profile(json.loads(data))
                if profile["name"] != name:
                    raise ValueError
                profiles[name] = profile
            except (ValueError, TypeError, RecursionError, OverflowError):
                self.recover("profile", name, data)
                if name in MODES:
                    profiles[name] = self.save({**default_profile(name), "enabled": False})
                else:
                    self.delete(name)
        return profiles

    def save(self, profile):
        profile = validate_profile(profile)
        data = json.dumps(profile, allow_nan=False, separators=(",", ":"))
        if len(data.encode("utf-8")) > PROFILE_LIMIT - 64:
            raise ValueError("Profile is too large. Remove some training examples.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO profiles VALUES (?, ?)", (profile["name"], data))
        return profile

    def delete(self, name):
        if name in MODES:
            raise ValueError("The six default profiles cannot be deleted.")
        with self.db:
            self.db.execute("DELETE FROM profiles WHERE name = ?", (name,))
            self.db.execute("DELETE FROM calibration WHERE profile=?", (name,))

    def import_file(self, filename):
        with Path(filename).open("rb") as handle:
            contents = handle.read(PROFILE_LIMIT + 1)
        if len(contents) > PROFILE_LIMIT:
            raise ValueError("Profiles cannot exceed 3 MiB.")
        try:
            data = json.loads(contents, object_pairs_hook=unique_json_object)
        except (ValueError, RecursionError) as error:
            raise ValueError("Profile must contain valid JSON.") from error
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
            raise ValueError("Unsupported profile format or version.")
        profile = validate_profile(data.get("profile"), imported=True)
        if profile["name"].casefold() in {name.casefold() for name in self.profiles()}:
            raise ValueError("A profile with that name already exists. Rename the profile in the JSON before importing.")
        return self.save(profile)

    @staticmethod
    def export_file(filename, profile):
        filename = Path(filename)
        content = json.dumps({"version": 1, "profile": validate_profile(profile)},
                             ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=filename.parent, mode="w", encoding="utf-8",
                                             delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(content)
            temporary.replace(filename)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
