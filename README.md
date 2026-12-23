# DAS Workbench

DAS Workbench is a desktop application for exploring marine distributed acoustic sensing (DAS) recordings. Select a cable section and time interval, compare waveforms and spectra, and save figures with the data and settings behind them.

## Downloads

| Download | Contents |
|---|---|
| [Mac · Apple silicon](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_0.4.0_macOS_arm64.zip) | CPU and Apple GPU |
| [Windows x64 · CPU](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS-Workbench-0.4.0-win-x64-CPU-c4.zip) | CPU |
| [Windows x64 · NVIDIA](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS-Workbench-0.4.0-win-x64-CUDA-g2.zip) | CPU and NVIDIA CUDA |
| [Illustrated user guide](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_User_Guide.pdf) | PDF · 24 pages, including a Svalbard detrending exercise |
| [Guide and worked examples](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_Standalone_User_Guide.zip) | ZIP · PDF, Word, recipes, figures and section scores |
| [Five-minute demonstration · silent](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_5min_Silent.mp4) | MP4 · on-screen captions and 25 chapters |
| [Five-minute demonstration · narrated](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_5min.mp4) | MP4 · original walkthrough with audio |
| [Video companion](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_Video_Companion.zip) | ZIP · English subtitles, transcript and chapters |
| [Application source](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_0.4.0_Source.zip) | ZIP · code, tests and build instructions |
| [Runtime notices](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/DAS_Workbench_Runtime_Notices.txt) | Library licences and corresponding source |
| [Checksums](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.4.0/SHA256SUMS.txt) | SHA-256 for the release files |

**Mac** — Extract the ZIP and move **DAS Workbench.app** to Applications.

**Windows** — Choose the CPU package for general use or the CUDA package for NVIDIA processing. Select **Extract All**, then open **DAS Workbench.exe** inside the extracted folder. Keep the accompanying `_internal` folder beside the executable.

Start with **Synthetic demo** to try the controls. For a guided analysis, follow the [Svalbard example](examples/README.md) or open an [example result bundle](https://github.com/shashidhar1801/DAS-Workbench/releases/download/v0.3.4.post1/DAS_Workbench_Example_Bundles.zip) using **Recording analysis → Open saved result**.

![Svalbard recording in DAS Workbench showing cable amplitude, a selected-channel spectrogram and the Welch power spectral density](docs/screenshots/recording-analysis.png)

*The Svalbard example shows how a selected channel relates to the surrounding cable. The time and distance controls at left define the interval shown in the plots.*

## Choose a workspace

| Workspace | What you can do |
|---|---|
| [Recording analysis](docs/USER_GUIDE.md) | Inspect a recording, select a trace, compare spectral windows and calculate statistics. Examine the Lake Zurich DAS, received pressure and nominal source signals at their native sampling rates. |
| [Array analysis](docs/ARRAY_ANALYSIS.md) | Detrend and bandpass traces, map spectral power, rank cable sections and compare filtered traces using a frequency–wavenumber (f–k) view. |
| Local phase analysis | Index compatible OOI North HDF5 files, display a full-fibre overview and run selected-channel spectra with pause and resume. |

The application keeps native DAS quantities separate from acoustic pressure. CPU processing uses float64. Optional Apple MLX and NVIDIA CuPy backends compute eligible OOI spectral FFTs. The application checks each GPU batch against the CPU reference and records the processing path in the result.

## Follow the five-minute demonstration

| Time | Example | Guide pages |
|---|---|---|
| 00:00 | Explore a sound along a fibre | 1 |
| 00:12 | Choose a workspace | 1–3 |
| 00:24 | Svalbard · select a cable section and verify the result | 4–8 |
| 01:24 | Mediterranean · compare spectral windows | 9–10 |
| 01:48 | Lake Zurich · align the recordings | 11 |
| 02:12 | Trondheimsfjord · choose a measurement | 12 |
| 02:24 | OOI North · compare filters, map power and inspect an arrival | 13–19 |
| 04:12 | OOI North · plan a longer job, resume and export | 20–24 |

[Read the transcript](docs/DAS_Workbench_Transcript.txt) · [View all chapters](docs/Video_chapters.csv) · [Get the example recordings and recipes](examples/README.md)

## Documentation

- [Installation and source builds](docs/INSTALLATION.md)
- [Quantities, units and scientific definitions](docs/SCIENTIFIC_SCOPE.md)
- [Numerical verification and tests](docs/VALIDATION.md)
- [Release history](CHANGELOG.md)

## Citation and licence

Shashidhar Siddagangaiah. *DAS Workbench* (0.4.0). [Software citation](CITATION.cff). Cite the [original data providers](examples/README.md) for the recordings you use.

The application code is available under the [MIT licence](LICENSE). See [third-party notices and corresponding source](THIRD_PARTY_NOTICES.md) for the bundled libraries.
