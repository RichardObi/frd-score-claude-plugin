# Changelog

## 1.2.0

- **Intensity scale.** `frd_inspect_inputs` (MCP tool and Python helper) now reports each folder's raw intensity range and mean on a sample of files, and warns when the folders differ. New guidance in the skill: both image sets must be exported the same way (bit depth, windowing, normalisation). In a test with frd-score 1.0.1, halving the brightness of a set moved FRD more than a real texture difference did; the `diagnostics` features show when this is happening.
- **Directory edition 1.2.0** (branch `directory-v1.2`, for the `directory` branch): Claude's plugin directory does not accept command lines, code or web addresses in a plugin's text, so that edition describes each procedure in words (`references/computing.md`) instead of shipping the Python helper. This full plugin is unchanged in that respect.

## 1.1.1

- **Works without the MCP server.** `skills/frd-score/references/python-helpers.md` holds the seven tools as one Python file (`frd_check_setup`, `frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`, plus `frd_estimate_time`) with the same names, arguments, result fields and frd-score 1.0.1 fixes as the server. Claude writes and runs it, from Python or as a shell command with JSON arguments, wherever it has a shell or code sandbox. It replaces the old CLI fallback, and it refuses mask folders whose count differs from the image folder.
- **Skill-only edition** on the `directory` branch (skills, manifest and icon only) for Claude's plugin directory, which does not accept local MCP servers from non-verified publishers. The skill is the same on both branches and uses the MCP tools when they are present.
- **Interpretation:** new `share_of_change_by_filter` (original, wavelet, LoG, diagnostics).
- **Accuracy:** the v1 feature description now matches what frd-score 1.0.1 computes. For 2D images, pyradiomics skips the configured LoG filter (frd-score turns each 2D image into a one-slice volume, below LoG's minimum size of 4 voxels per axis), so 2D v1 uses the original image and its four wavelet bands: 385 radiomic features plus 13 image diagnostics. 3D volumes also get four LoG scales and eight wavelet bands (1,001 plus 13). The FRD paper reports m = 464. v0 uses 102 features of the original 2D image (including shape).

## 1.1.0

A full review of 1.0.0 against how Claude calls MCP tools, against the FRD paper, and against later work that uses FRD.

### Running as a tool

- **Long jobs no longer block.** Heavy tools start a background job and wait up to `wait_seconds` (default 45, below common 60-second client limits), then return a `job_id` to follow with the new `frd_job_status`. A new `frd_cancel_job` stops a job. Jobs run one at a time, so parallel jobs don't oversubscribe the CPU.
- **Progress.** Per-image progress for every job, and MCP `notifications/progress` while a call waits, when the client sends a progress token.
- **Clean cancellation.** Workers run in their own process group; cancelling, timing out or closing the server stops the worker and its multiprocessing children (1.0.0 could leave them running).
- **UTF-8 stdio on every platform.** Non-ASCII paths and text could break the JSON stream on Windows.
- **Readable results.** Each result starts with a one-line summary followed by compact JSON. Interpretation plots are returned as images Claude can see.
- **Output folders.** Every run writes into its own new folder: under the `output_dir` argument, else the plugin's *Output folder* setting, else `frd_outputs` in the project (`CLAUDE_PROJECT_DIR`), else `~/frd-score-outputs`. Never the plugin folder or the server's unknown working directory, and nothing is overwritten. Relative paths resolve against the project.
- **Settings.** Optional *Python for FRD* and *Output folder* plugin settings, which work in the desktop app, where shell variables like `FRD_PYTHON` are not inherited.
- **Environment discovery.** Failed lookups are cached briefly; the macOS `/usr/bin/python3` stub, which opens an install dialog, is skipped.
- **MCP protocol 2025-11-25** is negotiated, with older versions still accepted.

### Correctness

- **Images actually used are reported.** frd-score silently skips images whose mask has one voxel or fewer, and (v1) images with NaN features; results now list counts and examples per set.
- **Mask pairing is checked before running.** frd-score pairs masks with images by sorted order and only logs a warning when counts differ; mismatched counts are now an error, and mismatched names a warning.
- **OOD file names stay aligned with scores** when images are skipped (frd-score 1.0.1 shifts them).
- **Reproducibility.** `seed` (default 0) seeds sample matching, validation splits and t-SNE.
- **Feature CSVs** go to the run folder instead of the parent of the user's data folder.
- **Interpretation** reports signed, standardised effect sizes (pooled SD), so features that are nearly constant in the reference can't dominate. It also reports features accounting for half of the change and each feature class's share.
- **Input checks** also cover varying image sizes, colour images (converted to greyscale by frd-score), multi-frame files, unreadable files and more unsupported formats.

### New tools from the FRD paper

- `frd_nearest_reference`: classify images by the nearest labelled reference set (abnormality example, Eq. 6).
- `frd_compare_pairs`: per-image and per-feature changes between paired images (interpretability, Sec. 6).
- `frd_detect_ood` now returns score distributions, the most and least out-of-domain images, and the threshold rule; `counting` is documented as the paper's Eq. 5.

### Skill

- New `references/applications.md`: every use case with its evidence and exact tool calls. Covers generator evaluation, OOD and drift, corruption and adversarial screening (including Mahmoud et al., MIDL 2026), abnormality scoring, interpretability, pretraining-data selection (MRI-CORE), challenge use (MAMA-SYNTH), segmentation QC, use beyond radiology, and what FRD cannot show (memorisation, clinical validity).
- The skill description now triggers on all of these uses; workflow, baselines and reporting were rewritten.

## 1.0.0

First version: skill plus local MCP server with `frd_check_setup`, `frd_inspect_inputs`, `frd_compute`, `frd_save_stats`, `frd_detect_ood`.
