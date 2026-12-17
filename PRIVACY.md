# KAASHIFY AirControl privacy policy

AirControl processes webcam frames and hand landmarks locally in memory using the bundled MediaPipe model. Starting the camera enables tracking, including while the preview is hidden. Standby disables commands. Stop the camera or quit AirControl to stop capture. AirControl does not record or upload webcam footage, send analytics or crash reports, or contact an update service.

## What stays on your PC

Both Windows editions use `%LOCALAPPDATA%\KAASHIFY\AirControl\settings.sqlite3` by default. A custom `--data-directory` changes that location. The database contains preferences, calibration, profiles, commands, hand points from custom gesture examples and recovery records for damaged settings. Mappings may contain application paths and website addresses. Anyone with access to the database can read it.

Enabling launch at sign-in adds a Windows startup entry for your account. Disable it in Settings before deleting a portable copy. Uninstall the installed edition in **Windows Settings → Apps → Installed apps**. To erase saved profiles and settings, quit AirControl and delete its data directory. This resets both editions if they share that directory. Remove any exports and backups separately.

## Actions you choose

- Exported profiles can include gesture points and commands. Review the JSON before sharing it. Copy diagnostics puts version, mode, control state and available frame rates on the clipboard.
- Confirmed screenshots use Windows capture tools. Clipboard history, syncing and screenshot storage depend on your Windows settings.
- Commands can type into other programs, open websites or start applications. Those destinations may send or store information under their own privacy policies. Check mappings and the foreground app before activating control.
- Following project links or downloading releases uses GitHub, which has its own [privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).

For privacy questions, contact the [maintainer](https://github.com/CarDinN-dev). Avoid posting private profiles or images in public issues.
