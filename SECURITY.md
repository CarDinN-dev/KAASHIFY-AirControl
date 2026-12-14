# KAASHIFY AirControl · Security

## Boundaries

- The webcam is opened only after a local user action. Capture and inference are in-process with one latest-frame slot each. The program makes no network calls for tracking, settings, training, telemetry or updates. Opening an explicitly mapped website uses the Windows browser handler.
- The packaged application and installer run at ordinary user integrity. Native input respects Windows UIPI, UAC and secure desktop restrictions. A failed injection invalidates Active state. Windows may block release while the secure desktop is in control.
- Output starts disabled. A registered global emergency stop is required before activation. Missing dominant landmarks, a low handedness score, a 300 ms stale frame, a disconnected camera, emergency stop and fatal exceptions release owned input and cancel macro schedules. The app only releases input it owns.
- Confirmation is required for launches, websites, screenshots, locking and selected system chords. Macros accept typed action data, validated keyboard chords and bounded delays. Application launches take a local absolute executable and supply no arguments or shell evaluation.
- Imported files are bounded, versioned JSON with checked commands, keys, URLs, absolute paths, dimensions and finite landmark values. Imports cannot overwrite an existing profile and start with mappings disabled. SQLite stores derived points and settings under the Windows account. Profile exports contain those derived points, command definitions and other profile metadata.

## Dependency and supply-chain checks

The runtime lock includes SHA-256 hashes. Build scripts verify the exact model hash. The [dependency scan](docs/dependency-audit.json) records the pip-audit results for the installed runtime dependency versions. [SBOM](docs/SBOM.cdx.json) lists the Python runtime packages. [Attribution](THIRD_PARTY_LICENSES.md) lists the model, interpreter, platform libraries and build tools.

The package audit covers names and versions recognized by the Python advisory service. Native DLLs and model assets have separate upstream provenance and did not receive an independent binary audit. This build has no Authenticode signature. Application profile security and false activations still require validation with realistic gestures and foreground applications before broad deployment.
