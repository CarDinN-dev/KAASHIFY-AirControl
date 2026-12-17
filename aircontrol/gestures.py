"""Landmark geometry, cursor filtering and temporal gesture intent."""

from collections import deque
from dataclasses import dataclass
from math import atan2, degrees, dist, exp, pi, pow, sqrt

EDGES = (
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
    (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
)
FINGERS = ((5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))
SHORTCUT_GESTURES = (
    "Off-hand point", "Off-hand pinch", "Off-hand peace", "Off-hand fist",
    "Swipe left", "Swipe right", "Swipe up", "Swipe down",
    "Hands apart", "Hands together", "Hands up", "Hands left", "Hands right",
)
PINCHES = {8: "Pinch index", 12: "Pinch middle", 16: "Pinch ring", 20: "Pinch pinky"}
CLICK_TYPES = {"Pinch middle": "right", "Pinch ring": "middle", "Pinch pinky": "double"}
FLICK_DISTANCE = .105
FLICK_GAP = .16


def clamp(value, low=0.0, high=1.0):
    return min(high, max(low, value))


def swipe_direction(dx, dy, threshold=.17):
    if max(abs(dx), abs(dy)) <= threshold:
        return None
    if abs(dx) > abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"


@dataclass(frozen=True)
class Hand:
    side: str
    confidence: float
    points: tuple
    aspect: float = 0.75

    def xyz(self, index):
        x, y, z = self.points[index]
        return x, y * self.aspect, z

    @property
    def size(self):
        return max(.015, (dist(self.xyz(0), self.xyz(9)) + dist(self.xyz(5), self.xyz(17))) / 2)

    @property
    def center(self):
        return self.points[9][:2]

    @property
    def palm_normal(self):
        wrist = self.xyz(0)
        a = tuple(x - y for x, y in zip(self.xyz(5), wrist))
        b = tuple(x - y for x, y in zip(self.xyz(17), wrist))
        cross = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
                 a[0] * b[1] - a[1] * b[0])
        length = sqrt(sum(x * x for x in cross))
        return tuple(x / max(length, 1e-8) for x in cross)

    def angle(self, a, b, c):
        pivot = self.xyz(b)
        u = tuple(x - y for x, y in zip(self.xyz(a), pivot))
        v = tuple(x - y for x, y in zip(self.xyz(c), pivot))
        dot = sum(x * y for x, y in zip(u, v))
        length = sqrt(sum(x * x for x in u) * sum(x * x for x in v))
        return degrees(atan2(sqrt(max(0, length * length - dot * dot)), dot))

    def pinch_gap(self, tip=8):
        # Depth is inferred from a single camera. Retain it, but give image-plane contact more weight.
        x, y, z = (a-b for a, b in zip(self.xyz(4), self.xyz(tip)))
        return sqrt(x*x + y*y + .36*z*z) / self.size

    def pose(self, previous="", pinch=.27):
        size = self.size
        extended = tuple(
            self.angle(base, pip, tip) > 148 and self.angle(pip, dip, tip) > 143
            and dist(self.xyz(0), self.xyz(tip)) > dist(self.xyz(0), self.xyz(pip)) + .13 * size
            for base, pip, dip, tip in FINGERS
        )
        distances = {i: self.pinch_gap(i) for i in PINCHES}
        nearest = min(distances, key=distances.get)
        reach = {tip: (dist(self.xyz(0), self.xyz(tip)) - dist(self.xyz(0), self.xyz(base))) / size
                 for base, _, _, tip in FINGERS}
        if not any(extended) and distances[nearest] < .75 and max(reach.values()) < .29:
            return "Fist"
        pose = {
            (True, False, False, False): "Point",
            (True, True, False, False): "Peace",
            (True, True, True, True): "Palm",
        }.get(extended, "Neutral")
        # An extended index can coexist with a deliberate middle/ring/pinky pinch.
        # Exclude fingers tucked under the thumb during ordinary pointing or scrolling.
        candidates = [i for i in PINCHES if reach[i] > .05 or (pose == "Neutral" and i == nearest)]
        for i in sorted(candidates, key=lambda i: (PINCHES[i] != previous, distances[i])):
            limit = pinch if i == 8 else .27
            if distances[i] < limit + (.12 if previous == PINCHES[i] else 0):
                return PINCHES[i]
        return pose


class OneEuro:
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = self.position = self.raw = None
        self.velocity = (0.0, 0.0)

    def update(self, target, now, smoothing=1.):
        if self.last is None:
            self.position = target
        else:
            dt = max(.001, now - self.last)
            alpha = 1 - exp(-2 * pi * dt)
            raw_velocity = tuple((a - b) / dt for a, b in zip(target, self.raw))
            self.velocity = tuple(a + alpha * (b - a) for a, b in zip(self.velocity, raw_velocity))
            cutoff = 1.15 + 6.5 * sqrt(sum(v * v for v in self.velocity))
            blend = 1 - exp(-2 * pi * dt * cutoff / smoothing)
            self.position = tuple(a + blend * (b - a) for a, b in zip(self.position, target))
        self.last, self.raw = now, target
        return self.position


@dataclass(frozen=True)
class Intent:
    kind: str
    value: object = None


class PoseTimer:
    def __init__(self):
        self.pose = ""
        self.since = 0.0
        self.fired = False
        self.frames = 0

    def set(self, pose, now):
        if self.pose != pose:
            self.pose, self.since, self.fired, self.frames = pose, now, False, 0
        self.frames += 1

    def ready(self, now, delay):
        return self.frames >= 2 and now - self.since >= delay


class GestureEngine:
    def __init__(self):
        self.filter = OneEuro()
        self.reset()

    def reset(self, keep_flick=False):
        self.primary, self.secondary = PoseTimer(), PoseTimer()
        self.dragging = self.armed = False
        self.fist_latched = False
        self.last_point = None
        if not keep_flick:
            self.palm_trail = deque()
            self.last_palm = self.flick_until = 0.0
        self.pinch_started = None
        self.mouse_origin = self.scroll_origin = self.swipe_origin = self.pair_origin = None
        self.cooldown = self.last_stamp = 0.0
        self.filter.reset()

    def _target(self, xy, settings):
        left, top, right, bottom = settings["bounds"]
        return (clamp((xy[0] - left) / (right - left)),
                clamp((xy[1] - top) / (bottom - top)))

    def _move(self, xy, now, settings, position, precision):
        target = self._target(xy, settings)
        # Relative mapping in precision mode avoids jumping when the mode changes.
        if precision:
            if self.mouse_origin is None:
                self.mouse_origin = xy, position
                self.filter.reset()
            anchor, cursor = self.mouse_origin
            target = tuple(clamp(a + (b - c) * .28) for a, b, c in zip(cursor, xy, anchor))
        else:
            self.mouse_origin = None
            power = 1 / settings["acceleration"]
            target = tuple(.5 + (.5 if a >= .5 else -.5) * pow(abs(a - .5) * 2, power)
                           for a in target)
        return Intent("move", self.filter.update(target, now, settings["smoothing"]))

    def _window_gesture(self, lead, other, now, delay):
        pose = self.primary.pose
        if pose in {"Palm", "Point", "Neutral"} and self.primary.ready(now, .12):
            self.fist_latched = False
        trail = self.palm_trail
        while trail and now - trail[0][2] > .28:
            trail.popleft()
        if pose == "Fist":
            # A second hand can disappear briefly as the palms overlap. Do not
            # turn that same two-hand clench into a grab when tracking returns.
            if other is not None:
                self.primary.fired = True
            if not self.fist_latched or other is not None:
                trail.clear()
            grab = not self.primary.fired and not self.fist_latched and self.primary.ready(now, max(.28, delay))
            if grab:
                self.fist_latched = True
            # Keep the start of a throw even if the fingers open near its end.
            if self.fist_latched and other is None:
                trail.append((*lead.center, now))
            return Intent("window", "Grab window") if grab else None
        if other is not None or self.pair_origin or now < max(self.cooldown, self.flick_until):
            trail.clear()
            return None

        # Motion blur can change the finger pose for a few frames during a flick.
        if self.fist_latched and pose == "Neutral":
            return None
        if pose != "Palm" and (not trail or now - self.last_palm > min(.12, delay)):
            trail.clear()
            return None
        x, y = lead.center
        if pose == "Palm":
            self.last_palm = now
        if len(trail) > 1 and any(abs(v - trail[-1][axis]) > FLICK_DISTANCE and
                                  abs(v - trail[-2][axis]) < .035 for axis, v in enumerate((x, y))):
            trail.pop()
        if self.fist_latched and (pose != "Palm" or self.primary.frames < 2):
            if pose == "Palm":
                trail.append((x, y, now))
            return None
        if pose == "Palm" and self.primary.frames >= 2:
            for ox, oy, start in trail:
                rise = oy - y
                if rise < .13 or rise < 1.45 * abs(x - ox):
                    continue
                if any(stamp > start and .15 < (oy - py) / rise < .85 for _, py, stamp in trail):
                    trail.clear()
                    self.flick_until = now + .5
                    return Intent("window", "Restore window")
        for ox, oy, start in trail:
            dx, dy = x - ox, y - oy
            direction = swipe_direction(dx, dy, FLICK_DISTANCE)
            if direction not in {"left", "right"} or abs(dx) < 1.3 * abs(dy):
                continue
            # After a dropped frame, a second sample near the destination confirms the jump.
            if not any(stamp > start and .15 < (px - ox) / dx < 1.15 for px, _, stamp in trail):
                continue
            trail.clear()
            self.flick_until = now + .5
            return Intent("window", f"Move window {direction}")
        trail.append((x, y, now))
        return None

    def _shortcuts(self, lead, other, now, delay, paired):
        if other is None:
            self.secondary = PoseTimer()
            self.swipe_origin = self.pair_origin = None
            return []
        pose = other.pose(self.secondary.pose)
        changed = self.secondary.pose != pose
        self.secondary.set(pose, now)
        if changed or self.swipe_origin is None:
            self.swipe_origin = (*other.center, now)
        if paired and pose == "Palm" and self.primary.pose == "Palm":
            a, b = lead.center, other.center
            current = (dist(a, b), (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, now)
            # Start a reverse gesture at the settled position, not halfway through
            # the previous spread. A long single movement should zoom only once.
            if self.pair_origin is None or now < self.cooldown:
                self.pair_origin = current
            gap, x, y = (a - b for a, b in zip(current[:3], self.pair_origin[:3]))
            gesture = ""
            # Small symmetric spreads move both palms in opposite directions.
            # Keep the larger threshold if one hand drifts or both pan together.
            symmetric = 3 * max(abs(x), abs(y)) < abs(gap)
            if abs(gap) > (.09 if symmetric else .13):
                gesture = "Hands apart" if gap > 0 else "Hands together"
            elif abs(x) > .16:
                gesture = "Hands right" if x > 0 else "Hands left"
            elif y < -.15:
                gesture = "Hands up"
            if (gesture and self.primary.ready(now, delay) and self.secondary.ready(now, delay)
                    and now >= self.cooldown):
                self.cooldown, self.pair_origin = now + .55, current
                return [Intent("shortcut", gesture)]
            age = now - self.pair_origin[3]
            if age > 1.5 or (age > 1.0 and abs(gap) < .035):
                self.pair_origin = current
            return []
        self.pair_origin = None
        if pose == "Palm" and now >= self.cooldown:
            x, y, start = self.swipe_origin
            dx, dy = other.center[0] - x, other.center[1] - y
            if now - start > .75:
                self.swipe_origin = (*other.center, now)
            elif self.secondary.ready(now, delay) and (suffix := swipe_direction(dx, dy)):
                self.cooldown, self.swipe_origin = now + .65, (*other.center, now)
                return [Intent("shortcut", f"Swipe {suffix}")]
        labels = {"Point": "Off-hand point", "Pinch index": "Off-hand pinch",
                  "Peace": "Off-hand peace", "Fist": "Off-hand fist"}
        if (pose in labels and not self.secondary.fired and now >= self.cooldown
                and self.secondary.ready(now, max(.42, 2 * delay))):
            self.secondary.fired, self.cooldown = True, now + .4
            return [Intent("shortcut", labels[pose])]
        return []

    def update(self, lead, other, now, settings, position, pointer=True, paired=True):
        if lead is None:
            self.reset()
            return [Intent("release")]
        if self.last_stamp and now - self.last_stamp > .28:
            self.reset()
            self.last_stamp = now
            return [Intent("release")]
        interval = now - self.last_stamp
        self.last_stamp = now
        delay = settings["confirm_ms"] / 1000
        previous = self.primary.pose
        pose = lead.pose(previous, settings["pinch_ratio"]) if isinstance(lead, Hand) else lead.pose(previous)
        # A short tap may cross the confirmation threshold on its release frame.
        # Count at most one normal frame interval and never accept a single-frame spike.
        tap = (pointer and previous.startswith("Pinch") and not self.primary.fired
               and self.primary.since >= self.flick_until
               and 0 < interval <= .085 and self.primary.ready(now, delay)
               and now - self.primary.since < settings["drag_ms"] / 1000)
        self.primary.set(pose, now)
        ready = self.primary.ready(now, delay)
        if not self.armed and self.palm_trail:
            # Only a fresh open palm can complete an interrupted one-hand flick.
            if pose == "Palm" and other is None and settings["window_gestures"] and now - self.last_palm <= FLICK_GAP:
                self.armed = True
            else:
                self.palm_trail.clear()
        if not self.armed:
            if pose in {"Point", "Palm", "Neutral"} and self.primary.ready(now, max(.15, delay)):
                self.armed = True
                if pose == "Palm" and other is None and settings["window_gestures"]:
                    self.palm_trail.append((*lead.center, now))
                    self.last_palm = now
            return []

        output = []
        opened = pose in {"Point", "Palm", "Neutral", "Peace"}
        if previous == "Pinch index" and pose != previous:
            if self.dragging:
                output.append(Intent("release"))
                # Opening the pinch while still moving must not throw the window.
                self.cooldown = max(self.cooldown, now + .35)
            elif (self.pinch_started is not None or tap) and opened:
                output.append(Intent("click", "left"))
            self.dragging, self.pinch_started = False, None
        elif tap and opened and previous in CLICK_TYPES:
            output.append(Intent("click", CLICK_TYPES[previous]))

        # A momentary neutral reading should not restart pointing confirmation.
        continuing = self.last_point is not None and now - self.last_point <= .15
        if pose != "Point" and not (pose == "Neutral" and previous == "Point" and continuing):
            self.last_point = None
        if pose not in {"Point", "Pinch index"} and self.last_point is None:
            self.filter.reset()
            self.mouse_origin = None
        if pose != "Peace":
            self.scroll_origin = None
        if settings["window_gestures"]:
            window = self._window_gesture(lead, other, now, delay)
            if window:
                return [*output, window]
            if pose.startswith("Pinch") and self.primary.since < self.flick_until:
                return output
        if pointer and pose == "Point" and (ready or continuing):
            self.last_point = now
            precision = settings["precision"] or (other and other.pose() == "Palm")
            output.append(self._move(lead.points[8][:2], now, settings, position, precision))
        if pointer and pose == "Pinch index" and ready:
            if self.pinch_started is None:
                self.pinch_started = self.primary.since
            if now - self.pinch_started >= settings["drag_ms"] / 1000:
                if not self.dragging:
                    output.append(Intent("hold", "left"))
                    self.dragging = True
                output.append(self._move(lead.points[8][:2], now, settings, position, settings["precision"]))
        if pointer and pose in CLICK_TYPES and ready and not self.primary.fired:
            self.primary.fired = True
            output.append(Intent("click", CLICK_TYPES[pose]))
        if pointer and pose == "Peace":
            x, y = lead.center
            if isinstance(lead, Hand):
                # Include the two fingertips so a wrist movement also scrolls.
                x, y = ((2*c + a + b)/4 for c, a, b in zip(lead.center, lead.points[8], lead.points[12]))
            if self.scroll_origin is None:
                self.scroll_origin = (x, y)
            ox, oy = self.scroll_origin
            tick = .045 / settings["scroll_speed"]
            dx, dy = x - ox, y - oy
            if ready and max(abs(dx), abs(dy)) >= tick:
                axis = "h" if abs(dx) > abs(dy) else "v"
                units = int((dx if axis == "h" else -dy) / tick)
                output.append(Intent("scroll", (axis, max(-5, min(5, units)))))
                self.scroll_origin = (x, y)
        if pose.startswith("Pinch") or pose == "Fist" or any(i.kind in {"click", "release"} for i in output):
            self.swipe_origin = self.pair_origin = None
            if other is None or other.pose() != self.secondary.pose:
                self.secondary = PoseTimer()
        else:
            output.extend(self._shortcuts(lead, other, now, delay, paired))
        return output
