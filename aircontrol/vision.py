"""Local hand inference and bounded camera pipeline."""

from dataclasses import dataclass, replace
from pathlib import Path
from threading import Condition, Event, Thread
from time import perf_counter as monotonic

import cv2
import mediapipe as mp

from .gestures import Hand

MODEL = Path(__file__).with_name("models") / "hand_landmarker.task"
cv2.setNumThreads(2)


class Tracker:
    def __init__(self, hands=2, confidence=0.55):
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=hands,
            min_hand_detection_confidence=confidence,
            min_hand_presence_confidence=confidence,
            min_tracking_confidence=confidence,
        )
        self.task = mp.tasks.vision.HandLandmarker.create_from_options(options)
        self.timestamp = -1

    def infer(self, frame, timestamp):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        self.timestamp = max(self.timestamp + 1, int(timestamp * 1000))
        result = self.task.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self.timestamp
        )
        height, width = frame.shape[:2]
        return tuple(
            Hand(labels[0].category_name, float(labels[0].score),
                 tuple((point.x, point.y, point.z) for point in points),
                 height / width)
            for points, labels in zip(result.hand_landmarks, result.handedness)
            if labels and len(points) == 21
        )

    def close(self):
        self.task.close()


@dataclass(frozen=True)
class Snapshot:
    timestamp: float
    frame: object
    hands: tuple[Hand, ...]
    camera_fps: float
    inference_fps: float
    inference_ms: float
    pipeline_ms: float
    dropped: int


class Camera:
    def __init__(self, index, resolution, fps, low_light, adaptive, confidence):
        self.config = (index, resolution, fps)
        self.low_light = low_light
        self.adaptive = adaptive
        self.confidence = confidence
        self.available = Condition()
        self.stop = Event()
        self.frame = None
        self.snapshot = None
        self.error = ""
        self.workers = [Thread(target=self._capture, daemon=True, name="camera"),
                        Thread(target=self._infer, daemon=True, name="landmarks")]

    @property
    def open(self):
        return any(worker.is_alive() for worker in self.workers)

    def start(self):
        for worker in self.workers:
            worker.start()

    def close(self):
        with self.available:
            self.stop.set()
            self.frame = self.snapshot = None
            self.available.notify_all()

    def _fail(self, message):
        if not self.stop.is_set():
            self.error = message
        self.close()

    def _capture(self):
        index, (width, height), fps = self.config
        capture = None
        try:
            for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
                if self.stop.is_set():
                    return
                capture = cv2.VideoCapture(index, backend)
                if capture.isOpened():
                    break
                capture.release()
            if not capture.isOpened():
                self._fail("Camera unavailable. Check device selection and Windows camera privacy settings.")
                return
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            capture.set(cv2.CAP_PROP_FPS, fps)
            last = monotonic()
            rate = 0.0
            number = 0
            failed = 0
            while not self.stop.is_set():
                ok, frame = capture.read()
                stamp = monotonic()
                if not ok or frame is None:
                    failed += 1
                    if failed >= 4:
                        self._fail("Camera disconnected or stopped returning frames.")
                        return
                    self.stop.wait(.05)
                    continue
                failed = 0
                number += 1
                instant = 1 / max(stamp - last, .001)
                rate = instant if not rate else .92 * rate + .08 * instant
                last = stamp
                with self.available:
                    if self.stop.is_set():
                        return
                    self.frame = (number, stamp, frame, rate)
                    self.available.notify()
        except Exception as error:
            self._fail(f"Camera error. {error}")
        finally:
            if capture is not None:
                capture.release()

    def _infer(self):
        tracker = None
        number, dropped, rate, last = 0, 0, 0.0, monotonic()
        processing_width = 640
        sample = 0
        try:
            tracker = Tracker(confidence=self.confidence)
            tone = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)) if self.low_light else None
            while not self.stop.is_set():
                with self.available:
                    self.available.wait_for(
                        lambda: self.stop.is_set() or (self.frame and self.frame[0] != number)
                    )
                    if self.stop.is_set():
                        return
                    current, stamp, frame, camera_fps = self.frame
                dropped += max(0, current - number - 1)
                number = current
                started = monotonic()
                height, width = frame.shape[:2]
                if width > processing_width:
                    frame = cv2.resize(frame, (processing_width, round(height * processing_width / width)),
                                       interpolation=cv2.INTER_AREA)
                if tone is not None:
                    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
                    lab[:, :, 0] = tone.apply(lab[:, :, 0])
                    frame = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
                # Keep sensor orientation for handedness and mirror the pointer and preview together.
                detected = tracker.infer(frame, stamp)
                hands = tuple(replace(hand, points=tuple((1 - x, y, z) for x, y, z in hand.points))
                              for hand in detected)
                frame = cv2.flip(frame, 1)
                now = monotonic()
                instant = 1 / max(now - last, .001)
                rate = instant if not rate else .92 * rate + .08 * instant
                elapsed = (now - started) * 1000
                sample += 1
                if self.adaptive and sample % 60 == 0:
                    if elapsed > 25 and camera_fps > rate * 1.15:
                        processing_width = 480
                    elif elapsed < 13:
                        processing_width = 640
                last = now
                with self.available:
                    if not self.stop.is_set():
                        self.snapshot = Snapshot(stamp, frame, hands, camera_fps, rate,
                                                 elapsed, (now - stamp) * 1000, dropped)
        except Exception as error:
            self._fail(f"Tracking engine error. {error}")
        finally:
            if tracker is not None:
                tracker.close()
