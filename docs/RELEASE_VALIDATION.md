# KAASHIFY AirControl 1.1.0 · Package verification

Windows 11 x64 · December 14, 2026

[Download v1.1.0](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/tag/v1.1.0) · [Feature verification](FEATURE_TEST_REPORT.md) · [Gesture guide](../USER_GUIDE.md)

## Verify the current release

Download the [checksum file](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.1.0/SHA256SUMS.txt) alongside the installer or portable ZIP. From the download folder, compare the hash for the file you chose with its entry in the checksum file.

```powershell
Get-FileHash -Algorithm SHA256 .\KAASHIFY-AirControl-Setup.exe
Get-FileHash -Algorithm SHA256 .\KAASHIFY-AirControl-Portable.zip
```

Both downloads are unsigned. Quit AirControl before upgrading. To launch it from the desktop, select **Create a desktop shortcut** during setup. Check **About** for version 1.1.0 after launching. The camera starts off.

For local package checks, see [Development](../DEVELOPMENT.md). The portable verification command checks both downloads, extracts the archive and starts the packaged application with isolated settings.

## Earlier 1.0.4 files

The refreshed installer uses the [updated Windows shortcut definition](https://github.com/CarDinN-dev/KAASHIFY-AirControl/blob/cda88444367a5aa6d15c391355af618aa19f439a/packaging/AirControl.iss) with the original v1.0.4 executable. The portable ZIP is unchanged. If you downloaded the original installer, get a fresh copy of both the installer and the checksum file.

| File | SHA-256 |
| --- | --- |
| `KAASHIFY-AirControl-Setup.exe` | `84b567d8b1af8e860ba0ffde0d41ea03ae9845b28203dcff000f226377c17d0c` |
| `KAASHIFY-AirControl-Portable.zip` | `f24af72d8a9bc9e48267a4eaa97c1ebcb9cb1a891da7369ea00e190955b88f6e` |
| `KAASHIFY-AirControl.exe` inside each package | `690ccfa9a3c4e7c3e3a4e1bf5ae73124eeecc77542328483f6032fff70efe299` |

Both releases include the code license, third-party terms, model, guide and software inventory. The executable and installer are unsigned. KAASHIFY appears as the company in their file properties and as the publisher in Installed Apps. Windows may still show an unknown publisher when launching an unsigned download.

## Earlier 1.0.4 verification

- **Automated checks** passed for all 165 cases. The [feature report](FEATURE_TEST_REPORT.md) distinguishes real Windows targets from simulated inputs.
- **Integrity** passed for both entries in the [checksum file](https://github.com/CarDinN-dev/KAASHIFY-AirControl/releases/download/v1.0.4/SHA256SUMS.txt). All 1,201 ZIP paths, CRCs and file hashes matched the build. The model digest matched the pinned asset. All 1,201 files also matched after installation.
- **Portable startup** loaded the application, registered Ctrl+Alt+F10, handled an emergency-stop event and initialized the CPU model with the camera off. The extracted build generated the eleven [interface screenshots](screenshots) using a fresh settings directory.
- **Installation** upgraded an existing 1.0.3 per-user installation to 1.0.4 without a reboot. The settings database hash was unchanged across the upgrade. The installed executable passed the isolated startup test. Reopening from Start showed the existing Desktop profile with Window gestures enabled and the camera off. The settings store passed its integrity check.
- **Branding** matched the KAASHIFY icon at 16, 20, 24, 32, 40, 48, 64, 96, 128 and 256 pixels inside both Windows executables. A native test confirmed the process identity, small and large window icons, a visible test tray icon and matching logo pixels on the app, window, tray, keyboard and overlay. The installed title bar and dashboard were checked visually. Alt+Tab was verified through its icon source.
- **Taskbar refresh** installed the revised setup over 1.0.4. The executable and settings database hashes stayed unchanged. The Start menu and desktop shortcuts use `KAASHIFY-AirControl.ico` and the `KAASHIFY.AirControl` application ID. Windows returned matching application and shortcut icons at 24 and 48 pixels. After relaunching from Start, the blue KAASHIFY K was visually confirmed on the taskbar.
- **Scope** covered a real upgrade and portable extraction. Uninstall was intentionally skipped on the upgraded account. Use a separate clean Windows test account for the full install and uninstall script in [Development](../DEVELOPMENT.md).

© 2026 KAASHIFY
