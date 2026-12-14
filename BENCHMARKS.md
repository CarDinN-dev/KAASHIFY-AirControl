# KAASHIFY AirControl · Performance

## 1.1.0 pointer comparison

The same scripted sweep ran through both controllers with a simulated 16 ms UI timer. Distances below are computed over a 3,840-pixel desktop, using normalized coordinates before Windows rounding. The rapid sweep moved across 28% of the camera width per second. The stationary input alternated by ±0.4% of the camera width.

| Camera input | Largest rapid step, 1.0.4 → 1.1.0 | Stationary peak-to-peak movement, 1.0.4 → 1.1.0 |
| --- | ---: | ---: |
| 15 FPS | 105.6 → 26.4 px | 15.8 → 12.3 px |
| 30 FPS | 52.8 → 26.4 px | 8.2 → 6.3 px |
| 60 FPS | 26.4 → 26.4 px | 4.1 → 3.2 px |

These measurements describe controller output. Camera exposure, inference and Windows rendering affect perceived motion.

## 1.0.4 camera measurements

Measured on Windows 11 x64 on December 14, 2026. Both runs requested 640 × 480 at 30 FPS and used CPU inference. The camera benchmark runs with desktop output disabled. It retains aggregate counts and timings only.

| Workload | Duration | Frames processed | Dropped | FPS | Frame arrival to result, median / p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Normal camera | 8 s | 241 | 0 | 30.12 | 13.97 / 21.39 ms |
| Contrast enhancement on | 5 s | 151 | 0 | 30.19 | 19.56 / 29.03 ms |

No hand was present in these short camera runs. The rates measure the processing pipeline. Camera exposure, gesture confirmation, Windows input and display refresh add latency.

## Model and gesture tests

The CPU model detected at least one hand in 80 of 80 frames drawn from five repeated public hand images. After warm-up, median processing took 24.18 ms and the 95th percentile took 35.89 ms. The same tracker produced no hand detection in 12 blank test frames. The sample is too small and repetitive to estimate accuracy across users or lighting conditions.

Separately, the gesture controller received recorded public hand landmarks with scripted positions. It minimized, restored and moved a real test window across displays at 150% and 100% scaling. See the [verification report](docs/FEATURE_TEST_REPORT.md) for actions and limitations.

## Repeat locally

From the [development environment](DEVELOPMENT.md), run the following with a free webcam.

```powershell
.venv/Scripts/python.exe -m scripts.benchmark --camera 0 --seconds 8 --output build/normal.json
.venv/Scripts/python.exe -m scripts.benchmark --camera 0 --seconds 5 --low-light --output build/contrast.json
```

Repeat `--image` for each [public test image](https://github.com/google-ai-edge/mediapipe/tree/master/mediapipe/tasks/testdata/vision) and pass `--iterations 80` for the model check. The inputs were `pointing_up.jpg`, `right_hands.jpg`, `thumb_up.jpg`, `fist.jpg` and `victory.jpg`. User webcam images are absent from the repository and packages.
