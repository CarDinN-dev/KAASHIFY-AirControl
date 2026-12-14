# KAASHIFY AirControl 1.0.4 · Package verification

Windows 11 x64 · December 14, 2026

[Download v1.0.4](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/tag/v1.0.4) · [Feature verification](FEATURE_TEST_REPORT.md) · [Gesture guide](../USER_GUIDE.md)

## Verified files

| File | SHA-256 |
| --- | --- |
| `KAASHIFY-AirControl-Setup.exe` | `345dfae37bfaddfca4e88aca48d1f9b18ceb54e8fc9083e981382cf0c66a0c99` |
| `KAASHIFY-AirControl-Portable.zip` | `f24af72d8a9bc9e48267a4eaa97c1ebcb9cb1a891da7369ea00e190955b88f6e` |
| `KAASHIFY-AirControl.exe` inside each package | `690ccfa9a3c4e7c3e3a4e1bf5ae73124eeecc77542328483f6032fff70efe299` |

Both releases include the code license, third-party terms, model, guide and software inventory. The executable and installer are unsigned. KAASHIFY appears as the company in their file properties and as the publisher in Installed Apps. Windows may still show an unknown publisher when launching an unsigned download.

## Verification performed

- **Automated checks** passed for all 165 cases. The [feature report](FEATURE_TEST_REPORT.md) distinguishes real Windows targets from simulated inputs.
- **Integrity** passed for both entries in the [checksum file](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/SHA256SUMS.txt). All 1,201 ZIP paths, CRCs and file hashes matched the build. The model digest matched the pinned asset. All 1,201 files also matched after installation.
- **Portable startup** loaded the application, registered Ctrl+Alt+F10, handled an emergency-stop event and initialized the CPU model with the camera off. The extracted build generated the eleven [interface screenshots](screenshots) using a fresh settings directory.
- **Installation** upgraded an existing 1.0.3 per-user installation to 1.0.4 without a reboot. The settings database hash was unchanged across the upgrade. The installed executable passed the isolated startup test. Reopening from Start showed the existing Desktop profile with Window gestures enabled and the camera off. The settings store passed its integrity check.
- **Branding** matched the KAASHIFY icon at 16, 20, 24, 32, 40, 48, 64, 96, 128 and 256 pixels inside both Windows executables. The desktop and Start shortcuts resolve to icon index zero of the installed executable and use `KAASHIFY.AirControl`. A native test confirmed the same process identity, small and large window icons, a visible test tray icon and matching logo pixels on the app, window, tray, keyboard and overlay. The installed title bar and dashboard were checked visually. Taskbar and Alt+Tab were checked through their icon sources and application identity. Their live shell views were not inspected.
- **Scope** covered a real upgrade and portable extraction. Uninstall was intentionally skipped on the upgraded account. Use a separate clean Windows test account for the full install and uninstall script in [Development](../DEVELOPMENT.md).

© 2026 KAASHIFY
