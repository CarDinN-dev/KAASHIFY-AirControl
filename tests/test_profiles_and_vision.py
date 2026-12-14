import json
from pathlib import Path
from time import perf_counter, sleep

import numpy as np
import pytest

from aircontrol.gestures import Hand
from aircontrol.profiles import Store, default_profile, validate_step
from aircontrol.training import Recognition, evaluate, features, prepare, similarity, validate_model
from aircontrol.vision import Camera, Tracker
from test_gestures import hand_points


@pytest.mark.parametrize(("kind", "value"), [
    ("Website", "file:///C:/Windows/test.exe"), ("Website", "https://user:password@example.com"),
    ("Website", "https://example.com:abcd"), ("Application", r"\\server\dir\app.exe"),
    ("Application", r"C:\folder\tool.exe -arg"), ("Shortcut", "Ctrl+Ctrl+A"),
    ("Shortcut", "A+B"), ("Action", "arbitrary shell"),
])
def test_invalid_steps_rejected(kind, value):
    with pytest.raises(ValueError):
        validate_step({"kind": kind, "value": value})


def test_import_is_disabled_and_round_trips_without_overwrite(tmp_path):
    store = Store(tmp_path / "settings.sqlite3")
    file = tmp_path / "profile.json"
    profile = default_profile("Custom")
    profile.update(name="Imported tools", foreground="notepad.exe")
    profile["macros"]["Open"] = {"confirm": False, "steps": [{"kind": "Website", "value": "https://example.com"}]}
    store.export_file(file, profile)
    result = store.import_file(file)
    assert not result["enabled"] and not result["foreground"] and result["macros"]["Open"]["confirm"]
    with pytest.raises(ValueError, match="already exists"):
        store.import_file(file)
    assert store.profiles()["Imported tools"] == result
    store.db.close()


@pytest.mark.parametrize("content", [
    "{invalid", '{"version":1,"version":1,"profile":{}}', '{"version":true,"profile":{}}',
    '{"version":1,"profile":{"name":"x","mode":[]}}', "[]" * (2 * 1024 * 1024),
])
def test_invalid_import_never_mutates_database(tmp_path, content):
    store = Store(tmp_path / "settings.sqlite3")
    initial = store.profiles()
    file = tmp_path / "profile.json"
    file.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        store.import_file(file)
    assert store.profiles() == initial
    store.db.close()


def test_static_training_cross_validation_and_latch():
    point = Hand("Right", .99, hand_points("Point"))
    fist = Hand("Right", .99, hand_points("Fist"))
    positive = prepare([features(point, point.center)] * 5, "Static")
    negative = prepare([features(fist, fist.center)] * 5, "Static")
    model = {"kind": "Static", "threshold": .91, "examples": [positive] * 4, "negatives": [negative] * 2}
    assert evaluate(model) == (4, 4, 0, 2)
    recognizer = Recognition()
    matches = [recognizer.update(point, 1 + .1 * index, {"Select": model}) for index in range(8)]
    assert [result[0] for result in matches if result] == ["Select"]
    assert recognizer.update(fist, 2, {"Select": model}) is None
    assert recognizer.update(point, 2.1, {"Select": model}) is None
    assert recognizer.update(point, 2.4, {"Select": model})[0] == "Select"


def test_dynamic_samples_normalize_recording_length_and_reject_invalid_vectors():
    hand = Hand("Right", .99, hand_points("Point"))
    sequence = [features(hand, (hand.center[0] - i / 24, hand.center[1])) for i in range(24)]
    dynamic = prepare(sequence, "Dynamic")
    assert len(dynamic) == 12 and similarity(dynamic, dynamic) == 1.0
    stationary = prepare([features(hand, hand.center)] * 24, "Dynamic")
    assert similarity(dynamic, stationary) < .85
    model = {"kind": "Dynamic", "threshold": .91, "examples": [dynamic] * 3, "negatives": []}
    assert validate_model(model)["kind"] == "Dynamic"
    with pytest.raises(ValueError):
        validate_model({**model, "kind": []})
    with pytest.raises(ValueError):
        validate_model({**model, "examples": [[(float("nan"),) * 65] * 12] * 3})


def test_derived_landmarks_from_fixture_have_real_handedness_and_geometry():
    data = json.loads(Path(__file__).with_name("hand_landmarks.json").read_text(encoding="utf-8"))
    tracked = [tuple(Hand(**hand) for hand in frame) for frame in data["frames"]]
    assert len(tracked) >= 12 and any(len(frame) == 2 for frame in tracked)
    for frame in tracked:
        for hand in frame:
            assert hand.side in {"Right", "Left"} and 0.5 < hand.confidence <= 1
            assert len(hand.points) == 21
            assert 0.0 < hand.angle(5, 6, 7) <= 180.0
    sample = prepare([features(frame[0], tracked[0][0].center) for frame in tracked], "Dynamic")
    assert len(sample) == 12


def test_cpu_model_accepts_a_blank_frame_and_closes():
    tracker = Tracker()
    try:
        assert tracker.infer(np.zeros((240, 320, 3), dtype=np.uint8), perf_counter()) == ()
    finally:
        tracker.close()


def test_camera_disconnect_and_worker_resource_cleanup(monkeypatch):
    closed = []

    class Capture:
        def __init__(self, index, backend):
            self.count = 0

        def isOpened(self):
            return True

        def set(self, prop, value):
            return True

        def read(self):
            self.count += 1
            if self.count < 5:
                sleep(.02)
                return True, np.zeros((40, 60, 3), dtype=np.uint8)
            return False, None

        def release(self):
            closed.append("camera")

    class Processor:
        def __init__(self, confidence):
            pass

        def infer(self, frame, timestamp):
            return ()

        def close(self):
            closed.append("inference")

    monkeypatch.setattr("aircontrol.vision.cv2.VideoCapture", Capture)
    monkeypatch.setattr("aircontrol.vision.Tracker", Processor)
    stream = Camera(0, (640, 480), 30, False, False, .55)
    stream.start()
    try:
        for thread in stream.workers:
            thread.join(2)
        assert "disconnected" in stream.error.lower()
        assert sorted(closed) == ["camera", "inference"]
        assert stream.snapshot is None and not stream.open
    finally:
        stream.close()


def test_camera_detects_handedness_before_mirroring_the_preview(monkeypatch):
    frame = np.zeros((40, 60, 3), dtype=np.uint8)
    frame[:, :30] = 91
    hand = Hand("Right", .99, ((.2, .3, -.04),) * 21)
    detector_inputs = []

    class Processor:
        def __init__(self, confidence):
            pass

        def infer(self, image, timestamp):
            detector_inputs.append(int(image[0, 0, 0]))
            return (hand,)

        def close(self):
            pass

    monkeypatch.setattr("aircontrol.vision.Tracker", Processor)
    stream = Camera(0, (640, 480), 30, False, False, .55)
    stream.frame = (1, perf_counter(), frame, 30.0)
    worker = stream.workers[1]
    worker.start()
    try:
        deadline = perf_counter() + 2
        while stream.snapshot is None and perf_counter() < deadline:
            sleep(.01)
        snapshot = stream.snapshot
        assert snapshot is not None
        assert detector_inputs == [91]
        assert snapshot.frame[0, 0, 0] == 0
        assert snapshot.hands[0].side == "Right"
        assert snapshot.hands[0].points[8] == (.8, .3, -.04)
    finally:
        stream.close()
        worker.join(2)
