"""Save derived landmarks from a public two-hand test image."""

from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from aircontrol.vision import Tracker


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    original = cv2.imread(str(args.image))
    if original is None:
        parser.error("Unable to open the fixture image.")
    image = cv2.resize(original, (640, 480))
    tracker = Tracker()
    frames = []
    start = perf_counter()
    try:
        for index in range(16):
            shift = np.array([[1, 0, index - 8], [0, 1, index // 4]], dtype=np.float32)
            frame = cv2.warpAffine(image, shift, (640, 480))
            hands = tracker.infer(frame, start + index / 30)
            if hands:
                frames.append([asdict(hand) for hand in hands])
    finally:
        tracker.close()
    if len(frames) < 12 or not any(len(frame) == 2 for frame in frames):
        raise ValueError("The fixture needs at least 12 tracked frames and an instance of two hands.")
    args.output.write_text(json.dumps({"source": "https://storage.googleapis.com/mediapipe-assets/right_hands.jpg",
                                       "frames": frames}, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
