# Code signing policy

KAASHIFY AirControl releases through 1.2.2 are unsigned. We are seeking approval for the following arrangement. It applies only to future releases explicitly marked as signed.

> Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org/)

## Responsibilities

| Role | Maintainer | Responsibility |
| --- | --- | --- |
| Author and committer | [CarDinN-dev](https://github.com/CarDinN-dev) | Maintain the public source, locked dependencies and Windows build scripts. |
| Reviewer | [CarDinN-dev](https://github.com/CarDinN-dev) | Review each outside contribution before merging, including changes to workflows and packaging. |
| Approver | [CarDinN-dev](https://github.com/CarDinN-dev) | Check the source revision, build, version, tests and requested files before manually approving each request in SignPath. |

All team members must use multifactor authentication on GitHub and SignPath. A single maintainer currently holds all three roles. Automation may submit requests and cannot approve them.

## What gets signed

Only the [Windows signing workflow](https://github.com/CarDinN-dev/KAASHIFY-AirControl/blob/main/.github/workflows/sign-windows.yml) on the official repository's main branch may request signatures. It builds from the checked-out source. The portable ZIP and installer must contain the same signed `KAASHIFY-AirControl.exe`. The installer `KAASHIFY-AirControl-Setup.exe` receives a separate signature. Third-party files keep their original signatures or remain unsigned. The ZIP is covered by a SHA-256 checksum.

For a release marked signed, compare the download with its published SHA-256 checksum. Check **Properties → Digital Signatures → Details** for both the installer and the extracted application before running them. Windows should report a valid signature from **SignPath Foundation**. Stop if a check fails and [report the affected version and checksum](https://github.com/CarDinN-dev/KAASHIFY-AirControl/issues/new) without posting sensitive details.

[Privacy policy](PRIVACY.md) · [Third-party notices](THIRD_PARTY_LICENSES.md) · [Foundation terms](https://signpath.org/terms)
