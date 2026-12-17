"""Train and evaluate small, local landmark template classifiers."""

from math import dist, isfinite

STEPS = 12
WIDTH = 65
MIN_EXAMPLES = 3


def features(hand, anchor):
    wrist = hand.xyz(0)
    scale = hand.size
    values = tuple(round((coordinate - wrist[axis]) / scale, 5)
                   for index in range(21) for axis, coordinate in enumerate(hand.xyz(index)))
    return (*values, round(hand.center[0] - anchor[0], 5), round(hand.center[1] - anchor[1], 5))


def prepare(sequence, kind):
    if not sequence:
        raise ValueError("Hold a clearly tracked hand in view for the entire capture.")
    if kind == "Static":
        return (tuple(round(sum(frame[i] for frame in sequence) / len(sequence), 5)
                      for i in range(WIDTH - 2)) + (0.0, 0.0),)
    if len(sequence) < STEPS:
        raise ValueError(f"Dynamic samples require at least {STEPS} tracked frames.")
    return tuple(sequence[round(i * (len(sequence) - 1) / (STEPS - 1))] for i in range(STEPS))


def similarity(example, observed):
    pose_error = sum(dist(a[:-2], b[:-2]) for a, b in zip(example, observed)) / (WIDTH - 2)**.5
    motion_error = 0.0
    if len(example) > 1:
        motion_error = 1.7 * sum(dist(a[-2:], b[-2:]) for a, b in zip(example, observed))
    return max(0.0, 1 - (pose_error + motion_error) / len(example))


def score(model, sample, skip=None):
    positive = max((similarity(item, sample) for index, item in enumerate(model["examples"])
                    if index != skip), default=0.0)
    background = max((similarity(item, sample) for item in model["negatives"]), default=0.0)
    return positive if positive - background >= .025 else 0.0


def validate_model(model):
    kind = model.get("kind")
    if kind not in ("Static", "Dynamic"):
        raise ValueError("Select a static or dynamic gesture.")
    cutoff = model.get("threshold")
    if type(cutoff) not in {int, float} or not .5 <= cutoff <= .999:
        raise ValueError("Gesture threshold must be between 0.50 and 0.999.")
    expected = 1 if kind == "Static" else STEPS
    for key in ("examples", "negatives"):
        samples = model.get(key)
        if not isinstance(samples, (list, tuple)) or len(samples) > 16:
            raise ValueError("Each gesture supports up to 16 examples and 16 background samples.")
        for sample in samples:
            if not isinstance(sample, (list, tuple)) or len(sample) != expected:
                raise ValueError("Invalid landmark sample length.")
            for frame in sample:
                if (not isinstance(frame, (list, tuple)) or len(frame) != WIDTH or
                        any(type(value) not in {int, float} or abs(value) > 25 or not isfinite(value)
                            for value in frame)):
                    raise ValueError("Invalid landmark values.")
    if len(model["examples"]) < MIN_EXAMPLES:
        raise ValueError(f"Record at least {MIN_EXAMPLES} examples before saving.")
    return {key: model[key] for key in ("kind", "threshold", "examples", "negatives")}


def evaluate(model):
    model = validate_model(model)
    examples = model["examples"]
    positives = sum(score(model, item, skip=i) >= model["threshold"] for i, item in enumerate(examples))
    backgrounds = model["negatives"]
    false_hits = sum(
        score({**model, "negatives": backgrounds[:i] + backgrounds[i + 1:]}, item) >= model["threshold"]
        for i, item in enumerate(backgrounds)
    )
    return positives, len(examples), false_hits, len(backgrounds)


def conflicts(name, model, profile):
    from .gestures import Hand
    warnings = []
    for other, saved in profile["models"].items():
        if other != name and saved["kind"] == model["kind"] and any(
                score(saved, example) >= saved["threshold"] for example in model["examples"]):
            warnings.append(f"similar to {other}")
    if model["kind"] == "Static":
        poses = set()
        for sample in model["examples"]:
            frame = sample[0]
            points = tuple(frame[i:i+3] for i in range(0, 63, 3))
            poses.add(Hand("Right", 1, points, 1).pose())
        for pose in sorted(poses - {"Neutral"}):
            warnings.append(f"{pose} can overlap a built-in gesture")
    return warnings


class Recognition:
    def __init__(self):
        self.reset()

    def reset(self):
        self.motion = []
        self.candidate = None
        self.since = self.cooldown = 0.0
        self.latched = False
        self.scores = {}
        self.side = None

    def update(self, hand, now, models):
        if not models or hand is None:
            self.reset()
            return None
        if self.side != hand.side:
            self.reset()
            self.side = hand.side
        self.scores = {}
        self.motion.append((now, hand))
        self.motion = [(stamp, item) for stamp, item in self.motion if now - stamp < 1.20][-100:]
        static = prepare([features(hand, hand.center)], "Static")
        dynamic = None
        if len(self.motion) >= STEPS and now - self.motion[0][0] >= .80:
            anchor = self.motion[0][1].center
            dynamic = prepare([features(item, anchor) for _, item in self.motion], "Dynamic")
        best = None
        best_confidence = 0
        for name, model in models.items():
            sample = static if model["kind"] == "Static" else dynamic
            if sample is not None:
                confidence = score(model, sample)
                self.scores[name] = confidence
                if confidence >= model["threshold"] and confidence > best_confidence:
                    best, best_confidence = name, confidence
        if best != self.candidate:
            self.candidate, self.since = best, now
            if best is None:
                self.latched = False
        if best and not self.latched and now >= self.cooldown and now - self.since >= .16:
            self.latched, self.cooldown = True, now + .75
            return best, best_confidence
        return None
