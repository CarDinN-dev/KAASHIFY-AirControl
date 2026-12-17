# AirControl 1.2.0 · Local verification

Windows 11 x64 · December 17, 2026

The 1.2.0 build keeps the camera off on launch. Begin with **Practice**. Advanced window controls require both Desktop window gestures and the separate advanced setting.

## Results

| Check | Observed result |
| --- | --- |
| Automated tests | 237 passed, including 37 new regression cases. Commands and camera streams in the suite use test doubles or fixtures. |
| Emergency stop | A real Windows hotkey message posted during the first simulated Escape stopped the pending follow-up. Standby arrived after 2.8 ms in one run. This does not measure time from physical key press. |
| Window placement | A temporary native Qt window went from 1402 × 1046 to 672 × 353, resized to 941 × 494 and snapped to the top right quarter. Undo restored its exact original rectangle. Only this test window was targeted. |
| Practice | Verified that clicks, drags and macro previews stay in the simulator. A synthetic 90-frame camera stream exercised the Practice page, lighting guidance and disabled activation. |
| Gesture arbitration | A custom fist competing with Media mute produced only the built-in command once per hold, across two holds at 15, 30 and 60 FPS. |
| Input noise | 378,000 scripted frames across all six default modes at 15, 30 and 60 FPS produced zero actions. Each run simulated ten minutes of neutral input with one transient frame each second. |
| Recognition model | Five public hand photos repeated across 100 frames yielded 100 frames with hands. Median processing took 18.28 ms and p95 took 30.11 ms. No hands appeared in 30 blank frames. This narrow fixture cannot establish real-world accuracy. |
| Storage | Both packaged versions opened the same isolated test database in succession. The new version retained the selected Presentation-based profile and custom range. SQLite integrity check passed. Separate tests covered malformed records. |
| Interface | Captured all 14 pages, the light dashboard and the floating keyboard from the packaged app. Also checked the source at 845 × 580. Verified dark confirmation text, binding selection, profile switching, keyboard modifier reset and macro draft recovery. |
| Startup | The packaged application initialized Qt and the CPU model, registered Ctrl+Alt+F10 and handled a posted stop event with the camera off. |
| Distribution | Verified SHA-256 for both final files. Extracted the portable ZIP and ran the packaged self-test. All 1,201 archived files passed CRC checks and matched the build output byte for byte. |

## Reproduction

See [development instructions](../DEVELOPMENT.md) for the test, build, verification and hardware procedures. The primary regression cases are in [test_improvements.py](../tests/test_improvements.py). To reproduce the model sample, use the benchmark instructions in [BENCHMARKS.md](../BENCHMARKS.md) with the same five images and 100 iterations.

## Remaining checks

This local build is unsigned. Signing requires a trusted certificate. The review did not change the user's installation or test a full install and uninstall. Physical hotkey presses, live camera gestures across users and lighting conditions, mixed-DPI monitor throws, screen-reader behavior and real third-party app control remain hardware and integration checks. See the [user guide](../USER_GUIDE.md) for control details.
