# Checking a calculation

## Recording analysis

Open the source recording, select the interval and run the analysis. Choose **Numerical verification** and inspect the quantities, differences and tolerances in the Verification tab. Export the result, reopen the complete folder and compare the source identity, selection, units and settings. The saved verification status belongs to the calculation recorded in the bundle.

## Array analysis

Use **Check trace** to compare the selected trace against the reference calculation. Inspect the map, profile and section table separately. Reopen the bundle to check the saved files against the manifest. See [Array analysis](ARRAY_ANALYSIS.md) for the spectral power, filter and spatial definitions.

## Phase analysis

For eligible OOI spectra the application checks each GPU batch against CPU float64. Read the backend record to distinguish accepted GPU batches from results computed on the CPU. Pause and resume use the same input identity and spectral settings.

## Evaluation results

| Check | Observed result |
|---|---|
| Integrated Mac source | 132 tests passed |
| Mac array workflows | 44 workflows, 696 archived comparisons and 3,138 independent numerical checks passed |
| Windows CPU and CUDA packages | Each reproduced 1,167 section ranks across the eight shared settings |
| OOI phase spectra, 64-channel project | Apple MLX and NVIDIA CuPy each executed 128 eligible spectral batches, with CPU comparison |

See the [build and test commands](INSTALLATION.md), [independent calculations](../validation) and [recording details](../examples/README.md).
