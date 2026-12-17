# KAASHIFY AirControl · Windows development

Use Windows 11 x64, PowerShell 7, Python 3.12 x64, uv and Inno Setup 6. The build uses locked Windows/Python dependencies and verifies the model hash before packaging.

```powershell
uv python install 3.12
uv venv --python 3.12
uv pip sync --require-hashes requirements-dev.txt
.venv/Scripts/python.exe run_aircontrol.py
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/pip-audit.exe -r requirements.txt --require-hashes --disable-pip
.venv/Scripts/cyclonedx-py.exe requirements requirements.txt --output-reproducible --of JSON -o docs/SBOM.cdx.json
pwsh -File scripts/build_windows.ps1
pwsh -File scripts/verify_release.ps1 -Screenshots
```

Use `-InnoCompiler 'C:\Path\ISCC.exe'` if Inno Setup is installed outside the default paths. The executable goes in `dist/KAASHIFY-AirControl`. The installer, portable ZIP and checksums go in `release`. Keep the executable with its adjacent DLLs and local model. A release can be built without camera access.

Run full release verification in a Windows test account without an existing AirControl installation. It validates the portable archive, tests a temporary per-user installation and removes it after checking its executable and shortcuts. Use `-PortableOnly` on PCs with an existing installation to check the ZIP and checksums without changing the installation.

```powershell
.venv/Scripts/python.exe run_aircontrol.py --data-directory build/preview --capture-ui docs/screenshots --self-test build/source-smoke.txt
.venv/Scripts/python.exe -m scripts.benchmark --camera 0 --seconds 15 --output build/local-benchmark.json
.venv/Scripts/python.exe -m scripts.validate_windows --pointer --emergency --mouse --brightness
```

The standalone smoke test accepts the same `--self-test` flag and writes the result to the named file. Set `--data-directory` to a fresh location to avoid reusing personal profiles. For genuine input testing, use Notepad and an ordinary desktop app, calibrate first, and follow the hardware checklist in [BENCHMARKS.md](BENCHMARKS.md).

The end-to-end workflow tester opens temporary windows and invokes real system actions. Keep the named test window in focus. The window test needs two side-by-side displays. For the screenshot test, use rectangular capture mode and save any important clipboard contents beforehand. The media and slide tests use Edge and PowerPoint. Use `lock` only when someone is present to unlock the current Windows session.

```powershell
uv pip install --target build/end-to-end/tools --python .venv/Scripts/python.exe pywin32==312 pycaw==20260927
.venv/Scripts/python.exe -m scripts.verify_windows_workflows windows
.venv/Scripts/python.exe -m scripts.verify_windows_workflows screenshot
.venv/Scripts/python.exe -m scripts.verify_windows_workflows media
.venv/Scripts/python.exe -m scripts.verify_windows_workflows presentation
.venv/Scripts/python.exe -m scripts.verify_windows_workflows gaming
```

When updating dependencies, edit the `requirements*.in` files and regenerate their hashes. The runtime lock must use the development lock as a constraint, so tests and packaging exercise the same runtime versions.

```powershell
uv pip compile --no-header --generate-hashes --python .venv/Scripts/python.exe requirements-dev.in -o requirements-dev.txt
uv pip compile --no-header --generate-hashes --python .venv/Scripts/python.exe requirements.in -c requirements-dev.txt -o requirements.txt
```

## Signing a Windows release

SignPath approval is pending. Ordinary builds and pull requests run without signing credentials. Keep the [Code signing policy](CODE_SIGNING.md), privacy policy and release notes accurate as the project's status changes.

### One-time setup after approval

1. Enable MFA on both services. Configure the [GitHub trusted build system](https://docs.signpath.io/trusted-build-systems/github) for this repository and restrict signing to the reviewed `main` branch and `.github/workflows/sign-windows.yml`. Grant the SignPath GitHub App access only to this repository if required. Confirm eligibility of the reserved branding, Inno Setup, bundled model, Qt LGPL distribution and Windows runtime files with the Foundation.
2. In SignPath create two artifact configurations named `app` and `installer` from [app.xml](packaging/signpath/app.xml) and [installer.xml](packaging/signpath/installer.xml). Each expects one EXE inside the GitHub artifact ZIP. Require the Foundation certificate, timestamping, source verification and manual approval for each request. Grant the CI account submission rights only.
3. In GitHub create the `signpath` environment. Limit deployment to `main` and protect changes to that branch. Set environment variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG` and `SIGNPATH_SIGNING_POLICY_SLUG`. Store the submitter token as the environment secret `SIGNPATH_API_TOKEN`. Never commit it or put a private key in the repository.

### Each release

1. Check version resources against `aircontrol/__init__.py`, update the release links, notices and SBOM, and review the passing Windows build for the intended commit. Run **Sign Windows release** manually on `main`.
2. Review the repository, workflow, commit, artifact name and version in SignPath for each request. Approve the application first. The workflow verifies it and embeds it in the installer. Review and approve the installer separately within the next one-hour approval window.
3. Use only the final `signed-windows-*` artifact from the successful run. Verification checks the publisher, timestamp, product metadata, hashes, portable startup and temporary installation. For a local repeat, keep the signed app in `dist/KAASHIFY-AirControl` and the three release files in `release`, then run `pwsh -File scripts/verify_release.ps1 -Headless -RequireSigned` on a clean test account.
4. Tag that exact commit with a new version and upload the installer, ZIP and `SHA256SUMS.txt` together. Include the [Code signing policy](https://github.com/CarDinN-dev/KAASHIFY-AirControl/blob/main/CODE_SIGNING.md), signature status and workflow run in the release notes. Recheck downloaded hashes. Never replace an unsigned build under the same version or publish a failed signing run.

## Local verification

Run the full suite with `.venv/Scripts/python.exe -m pytest -q`. The cases in `tests/test_improvements.py` use simulated outputs. To check the packaged executable and archive without changing an existing installation, use `pwsh -File scripts/verify_release.ps1 -PortableOnly`. Add `-Headless` when a native Windows message loop is unavailable. The source and packaged self-tests keep windows hidden and the camera off.

For a signed distribution, pass `-SigningThumbprint` to the build script with the thumbprint of a trusted code-signing certificate in the current user's Personal store. The script signs the application and installer before producing checksums. Without that parameter it produces unsigned local builds. The signing path requires a certificate with a usable private key.

For a live trial, begin in Practice. Check both hands and a range of light levels. Measure click time, missed targets and unexpected actions during relaxed movement. Use a disposable document and spare resizable window for live input. Test the stop shortcut with a drag and delayed macro, then repeat with the camera disconnected. Test mixed-DPI boundaries, a missing destination and undo. Record counts and timings only.
