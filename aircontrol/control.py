"""Gate desktop commands and schedule validated macro steps."""

from collections import deque
from dataclasses import dataclass
from threading import Event, Thread
from enum import StrEnum
from math import dist
import os
from time import perf_counter as monotonic

from .gestures import FLICK_GAP, GestureEngine
from .profiles import DEFAULTS, sensitive
from .training import Recognition

STALE_AFTER = .30


def effective_bounds(settings, profile):
    if profile["mode"] == "Accessibility" and settings["bounds"] == DEFAULTS["bounds"]:
        return [.23, .21, .77, .79]
    return settings["bounds"]


class State(StrEnum):
    DISABLED = "Disabled"
    STANDBY = "Standby"
    ACTIVE = "Active"
    TRAINING = "Training"


@dataclass(frozen=True)
class Request:
    label: str
    steps: tuple
    confirmation: bool
    foreground: int | None
    pointer: tuple | None
    owner: tuple | None
    executable: str


class Commands:
    def __init__(self, windows):
        self.output = windows
        self.pending = None
        self.steps = ()
        self.due = 0.0
        self.last = ""
        self.error = ""
        self.latency = None
        self.count = 0
        self.history = deque(maxlen=6)
        self.timings = deque(maxlen=300)
        self.target = None
        self.message = ""
        self.brightness = None
        self.brightness_cancel = Event()
        self.brightness_error = ""

    def clear(self):
        self.pending, self.steps, self.target = None, (), None
        self.brightness_cancel.set()
        self.latency = None
        self.timings.clear()
        if not self.output.release():
            self.error = "Windows blocked release of injected input. Return to the interactive desktop."

    def _owner(self, handle):
        return self.output._window_owner(handle) if handle and hasattr(self.output, "_window_owner") else None

    def _matches(self, request):
        return bool(request.foreground and self.output.foreground() == request.foreground
                    and self._owner(request.foreground) == request.owner)

    def request(self, label, profile, now):
        if self.pending or self.steps:
            return
        tag = profile["bindings"].get(label)
        if tag is None:
            return
        kind, value = tag.split(": ", 1)
        if kind == "Macro":
            macro = profile["macros"][value]
            steps = tuple(macro["steps"])
            confirm = macro["confirm"]
        else:
            steps = ({"kind": "Action", "value": value, "delay": 0, "foreground": ""},)
            confirm = sensitive(steps[0])
        pointer = self.output.position() if confirm and any(step["kind"] == "Mouse" for step in steps) else None
        if getattr(self.output, "practice", False):
            self.output.preview(value, steps)
            self.record(value, now)
            return
        handle = self.output.foreground()
        owner = self._owner(handle)
        if handle and hasattr(self.output, "_window_owner") and not owner:
            raise OSError("Could not identify the target window.")
        request = Request(value, steps, confirm, handle, pointer, owner, self.output.foreground_exe())
        if request.confirmation:
            if not self.output.release():
                raise OSError("Could not release desktop input before confirmation.")
            self.pending = now + 20, request
        else:
            self._schedule(request, now)

    def confirm(self, now):
        if self.pending:
            expires, request = self.pending
            self.pending = None
            if now < expires:
                if request.foreground and self._owner(request.foreground) != request.owner:
                    raise OSError("Original window closed. Confirmation canceled.")
                if request.foreground and self.output.foreground() != request.foreground:
                    if not self.output.is_window(request.foreground) or not self.output.focus(request.foreground):
                        raise OSError("Could not restore focus to the original application. Confirmation canceled.")
                if not self._matches(request):
                    raise OSError("Target changed. Confirmation canceled.")
                self._schedule(request, now)
            else:
                self.message = "Confirmation expired."

    def _schedule(self, request, now):
        if not self.output.release():
            raise OSError("Could not release desktop input before the command.")
        self.target = request
        self.steps = request.steps
        self.due = now + self.steps[0]["delay"] / 1000

    def step(self, now, stamp):
        if self.pending and now >= self.pending[0]:
            self.pending = None
            self.message = "Confirmation expired."
        if not self.steps or now < self.due:
            return
        step, *rest = self.steps
        condition = step["foreground"]
        if not condition or condition == self.output.foreground_exe():
            kind, value = step["kind"], step["value"]
            if kind in {"Action", "Mouse", "Shortcut"}:
                if not self._matches(self.target):
                    # A step can explicitly target a different foreground application.
                    if not condition or condition == self.target.executable or step.get("repeat"):
                        self.clear()
                        self.message = self.last = "Canceled · target window changed"
                        return
                if kind == "Mouse" and self.target.pointer is not None:
                    self.output.move(self.target.pointer)
            if kind == "Action":
                repeat = self.action(value, stamp)
                if repeat:
                    rest.insert(0, repeat)
            elif kind == "Shortcut":
                self.output.shortcut(value)
            elif kind == "Mouse":
                if value.startswith("Scroll"):
                    self.output.scroll(("v", 1 if value == "Scroll up" else -1))
                else:
                    self.output.click("left" if value == "Double click" else value.split()[0].lower())
                    if value == "Double click":
                        rest.insert(0, self._repeat("Mouse", "Left click", 25))
            elif kind == "Application":
                self.output.launch(value)
            elif kind == "Website":
                os.startfile(value)
            if kind != "Action":
                self.record(self.target.label if step.get("repeat") else value, stamp)
        else:
            self.last = f"Skipped {step['value']} · foreground condition"
        self.steps = tuple(rest)
        if rest:
            self.due = now + rest[0]["delay"] / 1000

    def record(self, label, stamp):
        self.last = label
        self.latency = (monotonic() - stamp) * 1000
        self.count += 1
        self.timings.append(self.latency)
        if label != "Pointer" and (not self.history or self.history[0] != label):
            self.history.appendleft(label)

    @staticmethod
    def _repeat(kind, value, delay):
        return dict(kind=kind, value=value, delay=delay, foreground="", repeat=True)

    def _adjust_display(self, value):
        if self.brightness and self.brightness.is_alive():
            self.message = "Display adjustment still in progress."
            return False
        handle = self.output.foreground()
        stop = self.brightness_cancel = Event()

        def work():
            try:
                self.output._brightness(10 if value == "Brightness up" else -10, handle, stop)
            except OSError as error:
                if not stop.is_set():
                    self.brightness_error = str(error)

        self.brightness = Thread(target=work, daemon=True)
        self.brightness.start()
        return True

    def action(self, value, stamp):
        if value.startswith("Brightness ") and hasattr(self.output, "_brightness"):
            result = self._adjust_display(value)
        else:
            result = self.output.action(value)
        if result is False:
            self.last = f"Skipped · {value}"
        else:
            self.record(value, stamp)
            if result == "second escape":
                return self._repeat("Shortcut", "ESC", 150)

    def pointer(self, intent, stamp):
        kind, value = intent.kind, intent.value
        if kind == "release":
            if not self.output.release():
                raise OSError("Windows blocked release of injected input.")
        elif not self.pending and not self.steps:
            if kind == "click" and value == "double" and not getattr(self.output, "practice", False):
                handle = self.output.foreground()
                self.target = Request("Double click", (), False, handle, None, self._owner(handle),
                                      self.output.foreground_exe())
                self.output.click("left")
                self.steps = (self._repeat("Mouse", "Left click", 25),)
                self.due = monotonic() + .025
            else:
                getattr(self.output, kind)(value)
            label = (f"{value.title()} click" if kind == "click"
                     else {"hold": "Drag", "move": "Pointer", "scroll": "Scroll"}[kind])
            self.record(label, stamp)


@dataclass
class PointerMotion:
    current: tuple
    target: tuple
    stamp: float
    rendered: float
    remaining: float = 0.


class Controller:
    def __init__(self, windows):
        self.state = State.DISABLED
        self.commands = Commands(windows)
        self.gesture = GestureEngine()
        self.recognition = Recognition()
        self.profile_name = ""
        self.held_shortcut = self.sequence = None
        self.reset_windows()
        self.last_stamp = 0.0
        self.motion = None
        self.notice = ""
        self.recognized = None

    def state_to(self, state, notice=""):
        self.state, self.notice = state, notice
        self.release()

    def release(self, keep_flick=False):
        self.commands.clear()
        self.held_shortcut = self.sequence = None
        self.reset_windows()
        self.gesture.reset(keep_flick)
        self.recognition.reset()
        self.last_stamp = 0.0
        self.motion = None
        self.recognized = None

    def _move_pointer(self, now, target=None):
        # Render one bounded segment over the camera interval. Never extrapolate.
        motion = self.motion
        if motion is None:
            if target is None:
                return
            self.motion = motion = PointerMotion(target, target, self.last_stamp, now)
        else:
            dt = now - motion.rendered
            motion.rendered = now
            if target is not None:
                motion.remaining = min(1 / 15, self.last_stamp - motion.stamp)
                motion.target, motion.stamp = target, self.last_stamp
            if motion.current == motion.target or dt <= 0:
                return
            if dt >= motion.remaining:
                motion.current = motion.target
            else:
                motion.current = tuple(a + (b - a) * dt / motion.remaining
                                       for a, b in zip(motion.current, motion.target))
                motion.remaining -= dt
        self.commands.output.move(motion.current)
        self.commands.record("Pointer", motion.stamp)

    def select_hands(self, snapshot, settings):
        sides = {}
        for hand in sorted(snapshot.hands, key=lambda value: value.confidence, reverse=True):
            if hand.confidence >= settings["confidence"]:
                sides.setdefault(hand.side, hand)
        dominant = settings["dominant"]
        opposite = "Left" if dominant == "Right" else "Right"
        return sides.get(dominant), sides.get(opposite) if settings["two_hands"] else None

    def valid(self, snapshot, now, settings):
        return snapshot is not None and now - snapshot.timestamp < STALE_AFTER and bool(
            self.select_hands(snapshot, settings)[0]
        )

    def reset_windows(self):
        self.throw = self.anchor = self.span = self.undo_start = None
        self.zoom = 1.
        self.undo_fired = False
        self.preview = ""

    def _arrange(self, lead, other, now, settings):
        out = self.commands.output
        pose = self.gesture.primary.pose
        if self.throw:
            action, due, handle, owner, grabbed, destination = self.throw
            if (pose != "Palm" or other or out.foreground() != handle or out.grabbed != grabbed
                    or self.commands._owner(handle) != owner):
                self.commands.message = "Throw canceled"
                self.reset_windows()
            elif now >= due:
                if out.destination(action.endswith("right")) == destination:
                    self.commands.action(action, self.last_stamp)
                else:
                    self.commands.message = "Throw canceled · displays changed"
                self.reset_windows()
                self.gesture.reset()
            return True
        if not self.gesture.armed:
            return False
        if pose == "Peace" and other and other.pose() == "Fist":
            if self.undo_start is None:
                self.undo_start = now
            if not self.undo_fired and now - self.undo_start >= .6:
                self.commands.action("Undo window", self.last_stamp)
                self.undo_fired = True
            return True
        self.undo_start, self.undo_fired = None, False
        if not out.grabbed or not self.anchor:
            return False
        x, y = self.gesture._target(lead.center, settings)
        if pose == "Fist":
            resize = other and other.pose() == "Fist"
            if resize:
                gap = dist(lead.center, other.center)
                if self.span is None:
                    self.span = max(.08, gap), self.zoom
                self.zoom = max(.5, min(2.5, self.span[1]*gap/self.span[0]))
                x, y = self.anchor[1]
            else:
                self.span = None
                self.anchor = self.anchor[0], (x, y)
            if resize or dist(self.anchor[0], lead.center) > .035:
                out.arrange(x, y, self.zoom)
            return True
        if pose == "Palm" and self.gesture.primary.ready(self.last_stamp, .25):
            if x <= .04 or x >= .96:
                out.arrange(x, y, self.zoom, settings["window_layout"])
            self.anchor = None
        return False

    def _custom(self, lead, other, profile, now, stamp):
        hand = other or lead
        match = self.recognition.update(hand, stamp, profile["models"])
        if not match:
            return
        name, confidence = match
        label = f"Custom: {name}"
        self.recognized = (name, confidence, now + 1.1)
        for title, (first, last) in profile.get("sequences", {}).items():
            if last == name and self.sequence and self.sequence[:2] == (first, hand.side) and now <= self.sequence[2]:
                self.sequence = None
                label = f"Sequence: {title}"
                self.recognized = (title, confidence, now + 1.1)
                break
        else:
            self.sequence = (name, hand.side, now + 2)
        if label in profile["bindings"]:
            self.motion = None
            self.held_shortcut = (hand.side, hand.pose())
            self.commands.request(label, profile, now)

    def tick(self, snapshot, settings, profile, now, pointer_position=None):
        if self.state != State.ACTIVE:
            return
        if not self.valid(snapshot, now, settings):
            # Release all input immediately. Only a short palm trajectory can survive motion blur.
            if self.commands.pending or self.commands.steps:
                self.commands.message = "Canceled · tracking lost"
            self.release(keep_flick=bool(snapshot and len(snapshot.hands) < 2 and self.gesture.palm_trail
                                         and now - self.gesture.last_palm <= FLICK_GAP))
            return
        if self.profile_name != profile["name"]:
            self.release()
            self.profile_name = profile["name"]
        lead, other = self.select_hands(snapshot, settings)
        try:
            if self.held_shortcut and not any((h.side, h.pose()) == self.held_shortcut for h in (lead, other) if h):
                self.held_shortcut = None
            if self.commands.brightness_error:
                self.commands.message, self.commands.brightness_error = self.commands.brightness_error, ""
            if self.commands.pending or self.commands.steps:
                # Require a fresh neutral pose after confirmation or a macro ends.
                self.motion = None
                self.gesture.reset()
                self.recognition.reset()
                self.commands.step(now, snapshot.timestamp)
                return
            if self.last_stamp == snapshot.timestamp:
                self._move_pointer(now)
                return
            self.last_stamp = snapshot.timestamp
            pointer_enabled = profile["mode"] != "Gaming" or settings["gaming_pointer"]
            effective = settings
            if settings["window_gestures"] and (profile["mode"] != "Desktop" or not profile["enabled"]):
                effective = {**settings, "window_gestures": False}
            if profile["mode"] == "Accessibility":
                effective = {**effective, "bounds": effective_bounds(settings, profile),
                             "confirm_ms": max(140, settings["confirm_ms"])}
            position = pointer_position or self.commands.output.position()
            paired = any(key.startswith("Hands ") for key in profile["bindings"])
            intents = self.gesture.update(lead, other, snapshot.timestamp, effective, position, pointer_enabled, paired)
            advanced = effective["window_gestures"] and effective["advanced_windows"]
            if advanced and self.throw and any(i.kind == "release" for i in intents):
                self.reset_windows()
            if advanced and (self.throw or not any(i.kind in {"window", "release"} for i in intents)):
                if self._arrange(lead, other, now, effective):
                    self.motion = None
                    self.recognition.reset()
                    return
            if profile["mode"] == "Accessibility":
                intents = [intent for intent in intents if intent.kind in {"move", "release"}
                           or (intent.kind in {"hold", "click"} and intent.value == "left")]
            if not intents and self.gesture.last_point is not None:
                self._move_pointer(now)
            elif not any(intent.kind == "move" for intent in intents):
                self.motion = None
            for intent in intents:
                if intent.kind == "window":
                    self.recognition.reset()
                    out = self.commands.output
                    if advanced and intent.value.startswith("Move window") and lead.pose() == "Palm":
                        target = out.destination(intent.value.endswith("right"))
                        self.preview = f"{target} · Hold palm to throw, close to cancel"
                        handle = out.foreground()
                        self.throw = intent.value, now + .45, handle, self.commands._owner(handle), out.grabbed, target
                        self.motion = None
                        return
                    if advanced and intent.value.startswith("Move window"):
                        return
                    self.commands.action(intent.value, snapshot.timestamp)
                    if advanced:
                        self.reset_windows()
                        if intent.value == "Grab window" and out.grabbed:
                            self.anchor = lead.center, self.gesture._target(lead.center, effective)
                    self.recognized = (self.commands.last, None, now + 1.1)
                    return
                if intent.kind == "move":
                    self._move_pointer(now, intent.value)
                elif intent.kind == "shortcut" and profile["enabled"] and intent.value in profile["bindings"]:
                    if intent.value.startswith("Off-hand"):
                        if self.held_shortcut == (other.side, other.pose()):
                            continue
                        self.held_shortcut = (other.side, other.pose())
                    self.motion = None
                    self.recognized = (intent.value, None, now + 1.1)
                    self.commands.request(intent.value, profile, now)
                elif intent.kind != "shortcut":
                    self.commands.pointer(intent, snapshot.timestamp)
            # Reserve built-in poses for their entire hold, including their confirmation interval.
            pose = self.gesture.primary.pose
            off = other.pose() if other else ""
            label = "Off-hand " + ("pinch" if off == "Pinch index" else off.lower())
            reserved = (other and (label in profile["bindings"] or off == "Palm" and any(
                k.startswith(("Swipe ", "Hands ")) for k in profile["bindings"])))
            if not other:
                reserved = ((pointer_enabled and (pose.startswith("Pinch") or pose == "Peace"))
                            or (effective["window_gestures"] and pose in {"Fist", "Palm"}))
            if (reserved or self.held_shortcut or self.gesture.dragging or self.commands.pending
                    or self.commands.steps or not self.gesture.armed or not profile["enabled"]):
                self.recognition.reset()
            else:
                self._custom(lead, other, profile, now, snapshot.timestamp)
            self.commands.step(now, snapshot.timestamp)
        except (OSError, ValueError) as error:
            self.state_to(State.STANDBY, str(error))
