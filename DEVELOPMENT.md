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
