# KAASHIFY AirControl · Legal information

© 2026 KAASHIFY. The original AirControl code is distributed under the [Apache License 2.0](LICENSE). KAASHIFY names, logos, wordmarks and icons are excluded from that grant. Third-party components retain their own terms.

| Component | Version | Terms and provenance |
| --- | --- | --- |
| Google MediaPipe | 1.3.0 | Apache-2.0. The wheel's LICENSE and NOTICE ship with the release. [Source](https://github.com/google-ai-edge/mediapipe) |
| Google MediaPipe Hand Landmarker | float16/1 | Unmodified palm detection and hand landmark bundle. Apache-2.0. SHA-256 `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`. [Official asset](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) · [Model card and license provenance](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| OpenCV contrib wheels | 5.1.0.95 | Apache-2.0 with component-specific third-party terms. See the bundled wheel notices. [Source](https://github.com/opencv/opencv-python) |
| Qt and Qt for Python | 6.12.1 | Qt Core, Gui and Widgets with PySide6 Essentials and Shiboken, linked dynamically. See LGPL 3.0 and GPL 3.0 texts, Qt notices and the corresponding-source links below. [Upstream terms](https://doc.qt.io/qtforpython-6/licenses.html) |
| CPython | 3.12 | Python Software Foundation License and bundled component notices. [Source and license](https://www.python.org/downloads/source/) |
| PyInstaller | 6.22.3 | GPL with a bootloader exception permitting distribution of generated applications under their own terms. [License](https://pyinstaller.org/en/stable/license.html) |
| Inno Setup | 6.7.3 | Inno Setup license. [Source and license](https://github.com/jrsoftware/issrc/tree/is-6_7_3) |
| Windows runtime libraries | Varies by build | Microsoft Visual C++ runtime, Universal CRT and API set DLLs may accompany Python and native wheels. These retain Microsoft's terms. [Runtime redistribution](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files) |
| FlatBuffers Python | 25.12.19 | Apache-2.0. Copyright 2014 Google Inc. [Source](https://github.com/google/flatbuffers/tree/v25.12.19/python) · [License text](LICENSE) |
| Other Python packages | See SBOM | See the bundled notices under `third-party/wheels`. The [runtime SBOM](https://github.com/CarDinN-dev/KAASHIFY-AirControl/blob/main/docs/SBOM.cdx.json) is generated from the hashed runtime lock. Use `SBOM.cdx.json` beside the EXE for the packaged version. |

Qt libraries and binding modules are loose files in the distribution. Users may replace them with interface-compatible builds and reverse-engineer for debugging LGPL component modifications. AirControl does not verify or enforce the byte identity of those DLLs. Corresponding source for the Qt C++ libraries is available from the [Qt 6.12.1 source archive](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/) and the [Qt for Python 6.12.1 source archive](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/). The application uses Qt Core, Gui and Widgets under their LGPL option.

The KAASHIFY mark and wordmark are KAASHIFY branding. Navigation uses Unicode glyphs rendered by the system font.

The test repository contains derived points generated with Google's model from public MediaPipe test images of pointing, victory, a fist, a thumbs-up and two palms. The fixtures are outside the application package. [MediaPipe test assets](https://github.com/google-ai-edge/mediapipe/tree/master/mediapipe/tasks/testdata/vision)
