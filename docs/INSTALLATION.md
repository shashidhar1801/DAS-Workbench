# Install DAS Workbench

Download an [application package](https://github.com/shashidhar1801/DAS-Workbench/releases/tag/v0.4.0) for your computer. Compare its SHA-256 digest with [the release checksums](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/SHA256SUMS.txt). In macOS Terminal use `shasum -a 256 <archive>`. In Windows PowerShell use `Get-FileHash -Algorithm SHA256 -LiteralPath <archive>`, replacing `<archive>` with the ZIP path.

**Mac** — Extract the ZIP and move **DAS Workbench.app** to Applications.

**Windows** — Choose the CPU package for general use or the CUDA package for NVIDIA processing. Select **Extract All**, then open **DAS Workbench.exe** inside the extracted folder. Keep the accompanying `_internal` folder beside the executable.

Keep the [runtime notices](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_Runtime_Notices.txt) with the application. The application includes its Python runtime. Start with **Synthetic demo** or follow the [illustrated guide](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_User_Guide.pdf). Choose a writable folder for results and keep the source files available when you repeat a calculation.

## Build from source

Use Python 3.12 in a separate environment for each target. Run these commands from the source root.

### macOS on Apple silicon

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r packaging/requirements-macos-arm64.lock.txt
python -m pip install --no-deps -e ".[metal,test,build]"
python -m pip check
QT_QPA_PLATFORM=offscreen python -m pytest -q
python -m PyInstaller --clean packaging/DAS_Workbench.spec
codesign --verify --deep --strict 'dist/DAS Workbench.app'
~~~

### Windows x64

The shared tree contains both platform backends. To reproduce the source used for an individual Windows package, start with a fresh 0.4.0 checkout and run `git apply packaging/windows/c4.patch` for the CPU build or `git apply packaging/windows/g2.patch` for CUDA. The matching [SHA-256 lists](../packaging/windows) identify the Python modules, tests, packaging specification and project file used for each build. The Mac application uses the shared tree directly.

In PowerShell, use `c4` for a CPU environment. For the NVIDIA build, set `$Target` to `g2` before running the block. The g2 environment includes CUDA 13 libraries and CuPy. Use a compatible NVIDIA driver.

~~~powershell
$Target = "c4"
$env:DAS_BUILD_CUDA = if ($Target -eq "g2") { "1" } else { "0" }
$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
py -3.12 -m venv ".venv-$Target"
$Py = ".\.venv-$Target\Scripts\python.exe"
& $Py -m pip install --only-binary=:all: -r "packaging/requirements-windows-$Target.lock.txt"
& $Py -m pip install --no-deps -e ".[test,build]"
& $Py -m pip check
& $Py -m pytest -q -ra
& $Py -m PyInstaller --distpath "dist-$Target" --workpath "work-$Target" packaging/DAS_Workbench.spec
~~~

Keep the complete output folder together. The Windows packages use their own runtime and a process-local library search path.

## Run without packaging

Run `python -m das_workbench` in the selected environment. Use `python -m das_workbench public-gui` for the recording workspace or `python -m das_workbench array-gui` for the array workspace.

## Replaceable dependencies

Qt and PySide load dynamically. You may replace the libraries and debug your modifications. To rebuild, install your chosen dependency in an isolated environment, install the application from source and run the packaging command again. Preserve the [dependency notices](../THIRD_PARTY_NOTICES.md) and verify the resulting application.
