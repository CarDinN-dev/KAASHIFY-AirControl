"""Gate desktop commands and schedule validated macro steps."""

from dataclasses import dataclass
from enum import StrEnum
import os
from time import perf_counter as monotonic

from .gestures import FLICK_GAP, GestureEngine
from .profiles import sensitive
from .training import Recognition

STALE_AFTER = .30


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

    def clear(self):
        self.pending, self.steps = None, ()
        if not self.output.release():
            self.error = "Windows blocked release of injected input. Return to the interactive desktop."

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
        request = Request(value, steps, confirm, self.output.foreground() if confirm else None, pointer)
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
                if request.foreground and self.output.foreground() != request.foreground:
                    if not self.output.is_window(request.foreground) or not self.output.focus(request.foreground):
                        raise OSError("Could not restore focus to the original application. Confirmation canceled.")
                if request.pointer is not None:
                    self.output.move(request.pointer)
                self._schedule(request, now)

    def _schedule(self, request, now):
        if not self.output.release():
            raise OSError("Could not release desktop input before the command.")
        self.steps = request.steps
        self.due = now + self.steps[0]["delay"] / 1000

    def step(self, now, stamp):
        if self.pending and now >= self.pending[0]:
            self.pending = None
        if not self.steps or now < self.due:
            return
        step, *rest = self.steps
        condition = step["foreground"]
        if not condition or condition == self.output.foreground_exe():
            kind, value = step["kind"], step["value"]
            if kind == "Action":
                self.action(value, stamp)
            elif kind == "Shortcut":
                self.output.shortcut(value)
            elif kind == "Mouse":
                if value.startswith("Scroll"):
                    self.output.scroll(("v", 1 if value == "Scroll up" else -1))
                else:
                    self.output.click(value.split()[0].lower())
            elif kind == "Application":
                self.output.launch(value)
            elif kind == "Website":
                os.startfile(value)
            if kind != "Action":
                self.record(value, stamp)
        else:
            self.last = f"Skipped {step['value']} · foreground condition"
        self.steps = tuple(rest)
        if rest:
            self.due = now + rest[0]["delay"] / 1000

    def record(self, label, stamp):
        self.last = label
        self.latency = (monotonic() - stamp) * 1000
        self.count += 1

    def action(self, value, stamp):
        if self.output.action(value) is False:
            self.last = f"Skipped · {value}"
        else:
            self.record(value, stamp)

    def pointer(self, intent, stamp):
        kind, value = intent.kind, intent.value
        if kind == "release":
            if not self.output.release():
                raise OSError("Windows blocked release of injected input.")
        elif not self.pending and not self.steps:
            getattr(self.output, kind)(value)
            self.record(value if kind in {"click", "hold"} else {"move": "Pointer", "scroll": "Scroll"}[kind], stamp)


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
        self.last_stamp = 0.0
        self.motion = None
        self.notice = ""
        self.recognized = None

    def state_to(self, state, notice=""):
        self.state, self.notice = state, notice
        self.release()

    def release(self, keep_flick=False):
        self.commands.clear()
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

    def tick(self, snapshot, settings, profile, now, pointer_position=None):
        if self.state != State.ACTIVE:
            return
        if not self.valid(snapshot, now, settings):
            # Release all input immediately. Only a short palm trajectory can survive motion blur.
            self.release(keep_flick=bool(snapshot and len(snapshot.hands) < 2 and self.gesture.palm_trail
                                         and now - self.gesture.last_palm <= FLICK_GAP))
            return
        if self.profile_name != profile["name"]:
            self.release()
            self.profile_name = profile["name"]
        lead, other = self.select_hands(snapshot, settings)
        try:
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
                effective = {**effective, "bounds": [.23, .21, .77, .79],
                             "confirm_ms": max(140, settings["confirm_ms"])}
            position = pointer_position or self.commands.output.position()
            intents = self.gesture.update(lead, other, snapshot.timestamp, effective, position, pointer_enabled)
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
                    self.commands.action(intent.value, snapshot.timestamp)
                    self.recognized = (self.commands.last, None, now + 1.1)
                    return
                if intent.kind == "move":
                    self._move_pointer(now, intent.value)
                    self.commands.record("Pointer", snapshot.timestamp)
                elif intent.kind == "shortcut" and profile["enabled"]:
                    self.motion = None
                    self.recognized = (intent.value, None, now + 1.1)
                    self.commands.request(intent.value, profile, now)
                elif intent.kind != "shortcut":
                    self.commands.pointer(intent, snapshot.timestamp)
            if effective["window_gestures"] and self.gesture.primary.pose == "Fist":
                self.recognition.reset()
            elif (self.gesture.armed and not self.gesture.dragging and not self.commands.pending
                    and not self.commands.steps and profile["enabled"]):
                match = self.recognition.update(other or lead, snapshot.timestamp, profile["models"])
                if match:
                    self.motion = None
                    self.recognized = (match[0], match[1], now + 1.1)
                    self.commands.request(f"Custom: {match[0]}", profile, now)
            self.commands.step(now, snapshot.timestamp)
        except (OSError, ValueError) as error:
            self.state_to(State.STANDBY, str(error))
