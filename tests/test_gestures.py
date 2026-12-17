from dataclasses import dataclass
from math import sqrt

import pytest

from aircontrol.gestures import GestureEngine, Hand, Intent, OneEuro
from aircontrol.profiles import DEFAULTS


@dataclass
class Pose:
    label: str
    side: str = "Right"
    confidence: float = .99
    center: tuple = (.51, .44)
    points: tuple = ((.55, .45, 0),) * 21

    def pose(self, previous=""):
        return self.label


def update(engine, pose, t, other=None):
    return engine.update(Pose(pose), other, t, DEFAULTS, (.5, .5))


def arm(engine):
    update(engine, "Point", 1)
    update(engine, "Point", 1.18)
    assert engine.armed


def hand_points(pose):
    points = [(0.50, .68, 0)] * 21
    points[1:5] = [(.46, .66, 0), (.40, .61, 0), (.36, .58, 0), (.32, .54, 0)]
    for index, x in enumerate((.43, .49, .55, .60)):
        base = 5 + index * 4
        points[base] = (x, .52 + index * .02, 0)
        if pose != "Fist" and (index == 0 or pose == "Palm" or (index == 1 and pose == "Peace")):
            points[base + 1:base + 4] = [(x, .39, 0), (x, .31, 0), (x, .25, 0)]
        else:
            points[base + 1:base + 4] = [(x, .55, -.03), (x, .58, -.023), (x, .61, 0)]
    if pose == "Pinch index":
        points[4] = (.441, .249, .001)
    if pose == "Fist":
        points[4] = (.445, .61, .015)
    return tuple(points)


@pytest.mark.parametrize("pose", ["Point", "Fist", "Peace", "Palm", "Pinch index"])
def test_landmark_geometry(pose):
    hand = Hand("Right", .99, hand_points(pose))
    assert hand.pose() == pose
    assert abs(sqrt(sum(axis * axis for axis in hand.palm_normal)) - 1) < 1e-7


def test_start_while_pinching_does_not_arm():
    gesture = GestureEngine()
    for stamp in (1, 1.15, 1.3, 1.45, 1.6, 1.8):
        assert update(gesture, "Pinch index", stamp) == []
    assert not gesture.armed


def test_brief_noise_does_not_click_and_confirmed_pinch_clicks_once():
    gesture = GestureEngine()
    arm(gesture)
    assert update(gesture, "Pinch index", 1.20) == []
    assert update(gesture, "Point", 1.22) == []
    assert update(gesture, "Pinch index", 1.30) == []
    assert update(gesture, "Pinch index", 1.41) == []
    assert update(gesture, "Neutral", 1.44) == [Intent("click", "left")]
    assert update(gesture, "Neutral", 1.6) == []


@pytest.mark.parametrize("fps,frames", [(15, 2), (30, 3), (60, 6)])
@pytest.mark.parametrize("finger,button", [("index", "left"), ("middle", "right"),
                                          ("ring", "middle"), ("pinky", "double")])
def test_tap_crossing_confirmation_on_release(fps, frames, finger, button):
    engine = GestureEngine()
    arm(engine)
    for i in range(frames):
        assert not update(engine, "Pinch " + finger, 1.2 + i/fps)
    assert update(engine, "Point", 1.2 + frames/fps) == [Intent("click", button)]


def test_short_pinch_does_not_confirm_across_camera_stall():
    engine = GestureEngine()
    arm(engine)
    for t in (1.2, 1.23, 1.26):
        assert not update(engine, "Pinch index", t)
    assert not update(engine, "Point", 1.4)


@pytest.mark.parametrize("tip,label", [(8, "index"), (12, "middle"), (16, "ring"), (20, "pinky")])
def test_tip_contact_with_other_fingers_extended(tip, label):
    points = list(hand_points("Palm"))
    x, y, z = points[tip]
    points[4] = (x+.01, y, z+.05)
    assert Hand("Right", .99, points).pose() == "Pinch " + label


def test_scrolling_includes_movement_during_confirmation():
    engine = GestureEngine()
    arm(engine)
    events = []
    for i in range(5):
        events.extend(engine.update(Pose("Peace", center=(.5, .5-.02*i)), None,
                                    1.2+i/30, DEFAULTS, (.5, .5)))
    assert events == [Intent("scroll", ("v", 1))]


def test_synthetic_minute_of_transient_noise_emits_no_button_actions():
    gesture = GestureEngine()
    arm(gesture)
    marks = ("Fist", "Pinch index", "Pinch middle", "Pinch ring", "Pinch pinky", "Peace")
    output = []
    for frame in range(1800):
        pose = marks[(frame // 24) % len(marks)] if frame % 24 < 2 else "Neutral"
        output.extend(update(gesture, pose, 1.2 + frame / 30))
    assert output == []


def test_drag_starts_once_and_releases_without_click():
    gesture = GestureEngine()
    arm(gesture)
    output = []
    for stamp in (1.22, 1.34, 1.53, 1.70, 1.78, 1.88):
        output.extend(update(gesture, "Pinch index", stamp))
    assert output.count(Intent("hold", "left")) == 1
    assert any(intent.kind == "move" for intent in output)
    assert update(gesture, "Point", 1.91) == [Intent("release")]
    assert not gesture.dragging


def test_gap_releases_and_disarms():
    gesture = GestureEngine()
    arm(gesture)
    assert update(gesture, "Pinch index", 1.6) == [Intent("release")]
    assert not gesture.armed


def test_sustained_fist_never_pauses():
    gesture = GestureEngine()
    arm(gesture)
    output = []
    for stamp in (1.21, 1.34, 1.49, 1.63, 1.79):
        output.extend(update(gesture, "Fist", stamp))
    assert output == [] and gesture.armed


def window_pose(engine, t, label="Palm", center=(.5, .45), other=None):
    return engine.update(Pose(label, center=center), other, t,
                         {**DEFAULTS, "window_gestures": True}, (.5, .5))


def test_grab_once_per_clench_even_with_a_bad_frame():
    engine = GestureEngine()
    arm(engine)
    events = []
    for frame in range(75):
        label = "Neutral" if frame == 17 else "Palm" if 42 <= frame < 50 else "Fist"
        events.extend(window_pose(engine, 1.2 + frame / 30, label))
        expected = 0 if frame < 9 else 1 if frame < 59 else 2
        assert events == [Intent("window", "Grab window")] * expected
    assert engine.armed


def test_fist_requires_arming_and_releases_drag_first():
    engine = GestureEngine()
    for frame in range(9):
        assert not window_pose(engine, frame * .1, "Fist")
    arm(engine)
    for t in (1.22, 1.35, 1.55, 1.75):
        window_pose(engine, t, "Pinch index")
    assert engine.dragging
    assert window_pose(engine, 1.8, "Fist") == [Intent("release")]
    assert not window_pose(engine, 2.0, "Fist")
    assert window_pose(engine, 2.1, "Fist") == [Intent("window", "Grab window")]


@pytest.mark.parametrize("delay", [0, 1.2])
def test_open_and_lift_or_flick_up_later_restores_once(delay):
    engine = GestureEngine()
    arm(engine)
    events = []
    for t in (1.2, 1.35, 1.51, 1.62):
        events.extend(window_pose(engine, t, "Fist", (.5, .65)))
    for i in range(round(delay * 30)):
        events.extend(window_pose(engine, 1.65 + i / 30, center=(.5, .65)))
    for i, y in enumerate([.58, .50, .41, .35, .46, .56, .44, .38]):
        events.extend(window_pose(engine, 1.65 + delay + i / 30, center=(.5, y)))
    assert events == [Intent("window", "Grab window"), Intent("window", "Restore window")]


@pytest.mark.parametrize("direction,sign", [("left", -1), ("right", 1)])
@pytest.mark.parametrize("later", [True, False])
def test_throw_while_opening_or_later_without_bounce(direction, sign, later):
    engine = GestureEngine()
    arm(engine)
    events = []
    frames = [("Fist", 0)] * 14
    frames += [("Palm", 0)] * 20 if later else [("Fist", .05), ("Fist", .09)]
    frames += [("Palm", x) for x in (.12, .16, .18, .1, 0, 0)]
    for i, (pose, offset) in enumerate(frames):
        events.extend(window_pose(engine, 1.2 + i / 30, pose, (.5 + offset * sign, .5)))
    assert events == [Intent("window", "Grab window"), Intent("window", f"Move window {direction}")]


@pytest.mark.parametrize("path", [
    [.62] * 14, [.61, .48, .61, .61], [.62, .41, .41, .41],
    [.62 - i / 100 for i in range(40)], [.62, .67, .77, .79],
])
def test_opening_without_a_deliberate_lift_does_not_restore(path):
    engine = GestureEngine()
    arm(engine)
    for t in (1.2, 1.35, 1.51):
        window_pose(engine, t, "Fist", (.5, .62))
    for i, y in enumerate(path):
        assert not window_pose(engine, 1.55 + i / 30, center=(.5, y))


def test_two_hand_lift_never_restores_a_window():
    engine = GestureEngine()
    arm(engine)
    events = []
    for i in range(6):
        y = .6 - i * .05
        events.extend(window_pose(engine, 1.2 + i / 30, center=(.65, y),
                                  other=Pose("Palm", side="Left", center=(.3, y))))
    assert not any(event.kind == "window" for event in events)


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_repeatable_flick_from_rest_and_no_bounce(fps):
    engine = GestureEngine()
    arm(engine)
    events = []
    for frame in range(3 * fps):
        elapsed = frame / fps
        # Move out, immediately return to center, then deliberately flick back.
        x = .5 + .24 * max(0, 1 - abs(elapsed - 1.2) / .2) - .24 * max(0, 1 - abs(elapsed - 2.2) / .2)
        events.extend(window_pose(engine, 1.2 + elapsed, center=(x, .45)))
    assert events == [Intent("window", "Move window right"), Intent("window", "Move window left")]


@pytest.mark.parametrize("path", [
    [(.3 + i / 100, .5) for i in range(50)],  # slow horizontal drift
    [(.5, .5), (.6, .6), (.71, .72)],  # diagonal
    [(.5, .5), (.52, .62), (.49, .75)],  # vertical
    [(.5, .5), (.501, .5), (.74, .5), (.5, .5), (.5, .5), (.5, .5)],  # one-frame jump
    [(.5 + (-1)**i * .05, .45) for i in range(120)],  # stationary jitter
])
def test_ordinary_palm_motion_does_not_move_windows(path):
    engine = GestureEngine()
    arm(engine)
    for index, center in enumerate(path):
        assert not window_pose(engine, 1.2 + index / 30, center=center)


def test_two_palms_take_priority_and_tracking_loss_breaks_a_flick():
    engine = GestureEngine()
    arm(engine)
    events = []
    for index in range(5):
        offset = .05 * index
        events.extend(window_pose(engine, 1.2 + .04 * index, center=(.6 + offset, .5),
                                  other=Pose("Palm", side="Left", center=(.25 + offset, .5))))
    assert events == [Intent("shortcut", "Hands right")]
    assert not window_pose(engine, 1.4, center=(.45, .5))
    assert window_pose(engine, 2, center=(.2, .5)) == [Intent("release")]
    assert not window_pose(engine, 2.1, center=(.72, .5))
    assert not engine.armed


def test_blurred_flick_does_not_start_a_drag_or_click():
    engine = GestureEngine()
    arm(engine)
    events = []
    for frame in range(34):
        pose = "Palm" if frame < 5 or frame > 29 else "Pinch index"
        x = .45 if frame < 5 else .52 if frame == 5 else .59
        events.extend(window_pose(engine, 1.2 + frame / 30, pose, (x, .48)))
    assert events == [Intent("window", "Move window right")]
    assert not engine.dragging and engine.pinch_started is None


def test_pointing_and_dragging_never_start_a_flick():
    engine = GestureEngine()
    arm(engine)
    events = []
    for frame in range(40):
        pose = "Point" if frame < 15 else "Pinch index"
        events.extend(window_pose(engine, 1.2 + frame / 30, pose, (.3 + (frame % 10) * .04, .48)))
    assert not any(event.kind == "window" for event in events)
    assert engine.dragging


def test_two_palms_spread_and_swipe_gestures():
    gesture = GestureEngine()
    arm(gesture)
    other = Pose("Palm", side="Left", center=(.39, .44))
    assert update(gesture, "Palm", 1.22, other) == []
    assert update(gesture, "Palm", 1.33, Pose("Palm", side="Left", center=(.12, .44))) == [
        Intent("shortcut", "Hands apart")
    ]
    gesture.reset()
    arm(gesture)
    update(gesture, "Point", 1.22, other)
    out = update(gesture, "Point", 1.39, Pose("Palm", side="Left", center=(.14, .44)))
    assert Intent("shortcut", "Swipe left") in out


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_small_balanced_zoom_and_reverse(fps):
    engine = GestureEngine()
    arm(engine)
    events = []
    for i in range(3*fps):
        t = i/fps
        gap = .32 + .12 * max(0, min(1, (t-.8)*2, (2.5-t)*2))
        events.extend(window_pose(engine, 1.2+t, center=(.5+gap/2, .5),
                                  other=Pose("Palm", "Left", center=(.5-gap/2, .5))))
    assert events == [Intent("shortcut", "Hands apart"), Intent("shortcut", "Hands together")]


def test_one_moving_palm_and_two_fists_do_not_zoom_or_grab():
    engine = GestureEngine()
    arm(engine)
    for i in range(30):
        assert not window_pose(engine, 1.2+i/30, center=(.62+i*.004, .5),
                               other=Pose("Palm", "Left", center=(.34, .5)))
    for i in range(30):
        other = Pose("Fist", "Left") if i < 16 else None
        assert not window_pose(engine, 2.2+i/30, "Fist", other=other)
    for i in range(8):
        assert not window_pose(engine, 3.2+i/30, "Palm")
    result = [ev for i in range(20) for ev in window_pose(engine, 3.5+i/30, "Fist")]
    assert result == [Intent("window", "Grab window")]


def test_moving_palm_after_drag_drops_without_throwing():
    engine = GestureEngine()
    arm(engine)
    for i in range(20):
        window_pose(engine, 1.2+i/30, "Pinch index")
    assert engine.dragging
    events = [ev for i in range(7)
              for ev in window_pose(engine, 1.9+i/30, "Palm", (.35+i*.04, .5))]
    assert events == [Intent("release")]


def test_filter_reduces_stationary_jitter_without_pinching_range():
    smooth = OneEuro()
    raw = [(.5 + .006 * (-1)**i, .5) for i in range(60)]
    filtered = [smooth.update(xy, 1 + i * .033)[0] for i, xy in enumerate(raw)]
    assert max(filtered[20:]) - min(filtered[20:]) < .004
    for index in range(1, 21):
        moved = smooth.update((.9, .5), 3 + index * .033)
    assert moved[0] > .89
