# Array analysis in DAS Workbench 0.4.0

[Example settings](../examples/array) · [Recording sources](../examples/README.md)

## Open an example

1. Open **DAS Workbench**. Choose **Array analysis…** on the project toolbar or beneath the first two rows of buttons in **Recording analysis**. Use the toolbar overflow at the right if the window is narrow. The new workspace also opens directly with the command `array-gui`.
2. Use **Open recording…** to choose a native event file or one or more continuous OOI files. If a parent window has a recording selected, opening Array analysis copies the current regular channel grid and time selection from that window. The analysis controls are independent. The public-recording window passes its first selected stream. Use the stream list to choose another.
3. Match the preset to the recording and click **Apply preset**. Presets replace the current selection. Indices are zero based. The stop channel and end sample are excluded. For a custom selection, put the trace on the selected channel grid. Leave the section origin blank to start sections at the first selected point.
4. Read the sample and frame counts, frequency spacing, estimated working memory and storage before choosing **Analyse selection**. The new calculations use CPU float64. A job can be stopped at a processing boundary. During a transform or file write, wait for the acknowledgement. A stopped calculation publishes no partial bundle. The ordinary phase spectra retain their existing checkpoint and resume path. Array jobs have no checkpoint.
5. Use the branch menu for **Baseline**, **Bandpass** or **Hybrid f–k** on the map and trace views. Use the plot toolbar to zoom into time, frequency or cable position. The envelope panel displays all enabled branches. The signed spectrum and mask describe the baseline transform. Hover on the result banner for the caption and measurement qualifications.
6. **Check trace** replays the selected-trace checks. **Export bundle…** needs a fresh folder name. It produces full-extent figures regardless of screen zoom. Use **Reopen bundle…** on the folder to inspect results without the source drive. To repeat a calculation, open the original source and stream, load the saved settings, then reselect the optional matching association file. Changing controls leaves the previous displayed result in place until the next successful run. Export any result you wish to keep before closing or replacing it.

## OOI North fin-whale-associated recording

Open the file ending in **2021-11-04T020002Z.h5** in the additional 10-hour North collection. Its first vector time is **02:00:02.025 UTC** on 4 November 2021. Use **OOI** and **Apply preset**. For the paired contrast calculation, scroll to section 04 and choose **Pair HDF5…**. Use the matching Batch1 Baseline association for 02:00:02, locally indexed as **165.h5**. Pairing is optional for the plots. A filename alone cannot establish correspondence. The reader checks the acquisition, North grid, rate, clock range and pick indices.

| Setting | Selection |
|---|---|
| Channels | 5876 through 32320 at step 2, 13,223 loci, trace 13760 |
| Sampling | 12,000 samples at 200 Hz, elapsed time 0–60 s |
| Physical quantity | Processed phase in radians, scale 2π/65,536 per count |
| Detrending | Constant on each whole trace and separately in each complete spectral frame |
| Mapping | 200-sample periodic Hann, hop 100, 111 frames, 1 Hz frequency spacing |
| Target and reference bands | 14–28 Hz, with flanking bands 7–14 and 28–35 Hz |
| Time-domain filter | Butterworth prototype order 8, forward and reverse |
| Hybrid | 1,400–5,000 m/s apparent speed, Gaussian smoothing σ = 40 bins per axis |
| Edge handling | Filters use the full minute. RMS and maps exclude 400 samples at each end. |
| Cable screening | 54 nominal kilometre sections from 12 to 66 km. Top 25% rounded up gives 14 sections. |


**Reading the result.** Follow the channel-wise map and contrast profile as separate quantities. A broadband RMS maximum may coincide with a low target-to-flank ratio. In the envelope view, compare timing and spatial structure. The branches use separate colour scales. Cyan markers are published paired channel picks and can obscure the underlying image. Use the unannotated spectral map as a second view.


**Paired contrast.** A 1 s Hann periodogram is centred on each eligible pick. Target power is divided by the mean of corresponding powers in two 1 s windows centred 2 s before and after the pick. The ratio is expressed as 10 log₁₀. Both flanks must fit in the interior. A flank is excluded when another pick on that channel is less than one second from its centre. The catalogue uses second-resolution file origins. The OOI comparison assumes a +25 ms offset to the first recorded sample. Arrival identities are source associations and can be dependent across channels. They do not establish a count of animals, independently confirmed calls or detector accuracy.

## Other recordings

| Preset | How to use it | Scientific limit |
|---|---|---|
| Svalbard | Open the 05001–07000 MAT block. Apply **Svalbard**. Use the 30–60 Hz map and the bandpass trace. | Distance from shore is the saved spatial axis. Rounded coordinates fail the strict regular-grid check. |
| Med1 and Med4 | Open 091304.hdf5. Compare 73 and 291 samples with a 7-sample hop. Select **Hybrid** to inspect the speed mask. | The stored spacing follows channel IDs in steps of four. The unresolved gauge annotation remains separate. |
| Trondheim | Open 085437.hdf5 and apply **Trondheim**. For the tested spatial view select **Hybrid**. | Stored IDs advance by two. Keep native units and the interrogator time. Vessel identity, range and speed are unverified. |
| Lake | Open Humpback.h5, choose /DAS, /Recorder-C or /Source, then reapply **Lake** per stream. Compare the 30 s selections. | DAS retains the publisher scale. Only /Recorder-C represents received pressure. /Source is nominal. Without physical channel positions, the map uses indices and f–k is disabled. |
| Other OOI | Use **Default** and adjust the grid. The 1 kHz and 200 Hz control runs use channels [4000,5024), trace 4500 and the initial 10 seconds. | An OOI preset or matching band alone supplies no event label. |


## Calculation and file conventions

- **Detrending.** None retains the input, constant subtracts the mean, and linear removes the least-squares line including an intercept. The whole-trace choice precedes all branches. The frame choice affects the periodograms. Choose none for both to retain offsets in baseline spectral frames.
- **Bandpass.** The target limits set the digital Butterworth passband. Second-order sections are applied forward and backward with odd reflection. The combined amplitude response is the square of the magnitude of one pass. Cutoffs are therefore about −6 dB in amplitude. End effects may persist. The saved interior SD uses a separate pole-decay guide, the greater of the padding length and the ceiling of log(10⁻⁵)/log(maximum pole modulus). Standard map and RMS cuts use the explicit edge control.
- **Spectral mapping.** Each complete frame has one one-sided PSD value per frequency bin. The squared DFT is divided by the sampling rate times the sum of squared window weights. Interior positive frequencies are doubled. DC and the even-length Nyquist bin are included once. Power uses frequency-bin overlap with the selected interval. Every complete map frame is retained. The interval profile compares the mean density over the target band to that over both flanks together. The Welch curve averages linear PSDs. Undefined ratios have no finite dB value. The decibel reference in these array plots is one squared native unit, or one squared native unit per hertz. Use the existing calibrated received-level workflow for acoustic SPL.
- **Signed f–k.** Spectrum mode computes positive temporal frequencies and both signs of spatial frequency, with negative exponential Fourier convention on both axes. The data receive a temporal Tukey taper with α = 0.03. Power is |FFT/(Nchannel × Ntime)|², without one-sided doubling. The horizontal axis is cycles per metre. At positive frequency an arrival moving toward larger coordinates has negative k. Hybrid starts from the same baseline as Bandpass. Its initial mask requires the lower frequency ≤ f < upper frequency and vmin < f/|k| < vmax, excluding k = 0. The Gaussian-smoothed absolute-k quadrant is reflected in k, then inverse transformed. Smoothing can transmit values outside the hard mask. Different record lengths and apertures change the physical scale of a bin. Aperture, spatial sampling, projection, taper, cable coupling and edge wraparound all affect interpretation.
- **Geometry and size.** At least eight increasing metric positions are required for f–k. Deviations from the endpoint-derived uniform grid must be below one millionth of a grid interval. The app never interpolates missing positions. A stride selects points without spatial anti-alias filtering. The hybrid speed and spatial Nyquist gates reduce alias risk for the nominal mask. Out-of-band energy can still alias. Array analysis loads the selected slab into memory. Keep selections bounded. The original streamed overview remains available for long records.
- **Contents.** settings.json identifies the inputs, native quantity, decoded-sample digest, recipe and plan. numeric.h5 holds channels, distances or indices, frame centres, frequencies, per-branch trace, density, Welch PSD, integrated map, RMS, contrast, mean power, envelope preview and optional interior SD. The spectrum group stores full axes, block maxima and, if requested, full power and gain. The arrivals group contains selected row indices, relative samples, item codes, flank eligibility and eligible contrasts. sections.csv gives section medians and ranks when sections fit. Ties are resolved in coordinate order. For the North preset the last edge allows the two-step coordinate tolerance used for its nominal grid.
- **Integrity.** validation.json specifies the selected-trace check and binds it to the data and settings. checksums.json covers saved files. Reopening checks for changed contents. Checksums provide local integrity checks, without authentication. Verification of full arrays and catalogue outcomes is recorded separately in the review evidence. All plots also have PNG, PDF and SVG outputs. The envelope uses display maxima on subsampled channels. Signed-spectrum previews use maximum cells per block. Check **Save full f–k grid** before running if you need original spectral cells.

## Data credits

The OOI comparison uses [OOI North](https://doi.org/10.58046/5J60-FJ89), the [published enhancement work](https://doi.org/10.1121/10.0036696) and [paired-association study](https://doi.org/10.1121/10.0044257) with the [Baseline catalogue](https://doi.org/10.5281/zenodo.21220346). See also [Svalbard](https://doi.org/10.5281/zenodo.5823343), [Mediterranean](https://doi.org/10.5281/zenodo.15008561), [Trondheim](https://doi.org/10.5281/zenodo.18851481) and [Lake Zurich](https://doi.org/10.5281/zenodo.7886409). Retain original dataset citations and licence conditions when reusing data.
