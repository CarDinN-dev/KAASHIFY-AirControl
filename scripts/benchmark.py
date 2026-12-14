"""Measure the CPU model and optionally an ordinary camera. No frames are saved."""

from argparse import ArgumentParser
import json
from pathlib import Path
import platform
import statistics
import sys
from time import perf_counter as monotonic, process_time, sleep

import cv2
import numpy as np
import psutil

from aircontrol.vision import Camera, Tracker


def summary(values):
    if not values:
        return None
    return {"p50": round(statistics.median(values), 2),
            "p95": round(sorted(values)[round(.95 * (len(values) - 1))], 2)}


def model_bench(frames, iterations, contender):
    frames = [frames[min(len(frames) - 1, index * len(frames) // iterations)]
              for index in range(iterations)]
    workload = [frames[0]] * 12 + frames
    tracker = Tracker()
    try:
        timings = []
        hits = 0
        for index, frame in enumerate(workload):
            started = monotonic()
            hands = tracker.infer(frame, started)
            if index >= 12:
                timings.append((monotonic() - started) * 1000)
                hits += bool(hands)
        output = {"MediaPipe Tasks VIDEO": {"frames": iterations, "frames_with_hands": hits,
                                           "processing_ms": summary(timings)}}
    finally:
        tracker.close()
    if contender:
        sys.path.insert(0, str(contender.resolve()))
        from mp_palmdet import MPPalmDet
        from mp_handpose import MPHandPose
        detector = MPPalmDet(modelPath=str(contender / "palm_detection_mediapipe_2023feb.onnx"),
                             scoreThreshold=.55)
        regressor = MPHandPose(modelPath=str(contender / "handpose_estimation_mediapipe_2023feb.onnx"),
                              confThreshold=.55)
        timings, hits = [], 0
        for index, frame in enumerate(workload):
            started = monotonic()
            palms = detector.infer(frame)
            hands = [regressor.infer(frame, palm) for palm in palms[:2]]
            if index >= 12:
                timings.append((monotonic() - started) * 1000)
                hits += any(hand is not None for hand in hands)
        output["OpenCV Zoo ONNX detector and regressor"] = {
            "frames": iterations, "frames_with_hands": hits, "processing_ms": summary(timings)}
    return output


def camera_bench(index, seconds, fps, low_light):
    camera = Camera(index, (640, 480), fps, low_light, True, .55)
    camera.start()
    try:
        start = monotonic()
        while camera.snapshot is None and not camera.error and monotonic() - start < 12:
            sleep(.01)
        if camera.snapshot is None:
            return {"error": camera.error or "Camera startup timeout"}
        sleep(1)
        timestamp, start = 0, monotonic()
        cpu = process_time()
        inference, age = [], []
        observed, dropped, hand_frames = 0, 0, 0
        initial_dropped = camera.snapshot.dropped
        while monotonic() - start < seconds and not camera.error:
            snapshot = camera.snapshot
            if snapshot is not None and snapshot.timestamp != timestamp:
                timestamp = snapshot.timestamp
                inference.append(snapshot.inference_ms)
                age.append(snapshot.pipeline_ms)
                dropped = snapshot.dropped - initial_dropped
                hand_frames += bool(snapshot.hands)
                observed += 1
            sleep(.002)
        elapsed = monotonic() - start
        return {"device_index": index, "requested_fps": fps, "low_light_enhancement": low_light,
                "duration_s": round(elapsed, 2),
                "captured_frames_per_second": round((observed + dropped) / elapsed, 2),
                "inferred_frames_per_second": round(observed / elapsed, 2),
                "inferred_frames": observed, "frames_with_hands": hand_frames,
                "dropped_frames": dropped, "pipeline_ms": summary(age),
                "processing_ms": summary(inference),
                "process_cpu_pct_one_logical_core": round((process_time() - cpu) / elapsed * 100, 1),
                "process_rss_mib": round(psutil.Process().memory_info().rss / 1024**2, 1),
                "error": camera.error or None}
    finally:
        camera.close()
        for worker in camera.workers:
            worker.join(1.5)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, action="append", default=[])
    parser.add_argument("--contender", type=Path)
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--camera", type=int)
    parser.add_argument("--fps", type=int, choices=(15, 30, 60), default=30)
    parser.add_argument("--low-light", action="store_true")
    parser.add_argument("--seconds", type=float, default=12)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.iterations < 1 or args.seconds < 2:
        parser.error("Use at least one model iteration and two camera seconds.")
    cv2.setNumThreads(2)
    results = {"platform": platform.platform(), "processor": platform.processor(),
               "logical_cpus": psutil.cpu_count(), "opencv": cv2.__version__,
               "corpus": [path.name for path in args.image] or ["Synthetic blank frame"],
               "model_processing": {}}
    frames = []
    for path in args.image:
        image = cv2.imread(str(path))
        if image is None:
            parser.error(f"Cannot open {path}")
        frames.append(cv2.resize(image, (640, 480)))
    if args.camera is not None:
        results["camera"] = camera_bench(args.camera, args.seconds, args.fps, args.low_light)
    results["model_processing"] = model_bench(
        frames or [np.zeros((480, 640, 3), dtype=np.uint8)], args.iterations, args.contender)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
