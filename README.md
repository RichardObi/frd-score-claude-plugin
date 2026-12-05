# FRD: Fréchet Radiomic Distance for Claude

Compare and audit medical image datasets with the [Fréchet Radiomic Distance (FRD)](https://richardobi.github.io/frd/), right from a conversation with Claude. FRD measures how similar two sets of medical images are using standardised, interpretable radiomic features instead of features learned on natural images. In its evaluation it had the strongest average correlation with downstream task performance of the metrics tested (FID, KID, CMMD, RadFID), agreed best with expert readers' ratings of realism, and stayed stable with small datasets ([Konz, Osuala et al., *Medical Image Analysis*, 2026](https://doi.org/10.1016/j.media.2026.103943)).

## What you can do with it

- **Evaluate generative models.** Score synthetic, translated, reconstructed or harmonised images against real ones; rank models and checkpoints; restrict the comparison to a tumour or organ with masks.
- **Detect out-of-domain data and drift.** Flag images from a new scanner, site or protocol, get a dataset-level score (nFRD) for an incoming dataset, and track drift over time.
- **Screen for corrupted or adversarial inputs.** FRD separated FGSM-attacked image sets from clean ones in almost all cases across seven medical datasets, and Mahmoud et al. (MIDL 2026) found that attacks constrained to keep FRD low largely failed.
- **Score abnormality** against a healthy reference, or assign images to the nearest of several labelled reference sets.
- **Explain differences.** See which radiomic features (intensity, texture, fine or coarse scale) differ between two image sets, or changed between paired inputs and outputs of a model, and which images changed most.
- **Choose pretraining or source data** that is closest to a target task.

Claude knows the evidence and the right settings for each case (`skills/frd-score/references/applications.md`), sets up fair baselines, and explains results in plain language.

## Tools

| Tool | What it does |
|---|---|
| `frd_inspect_inputs` | Pre-flight check: image counts, 2D/3D, sizes, colour, unreadable files, mask pairing |
| `frd_compute` | FRD between a reference and a comparison set; optional interpretation with plots |
| `frd_detect_ood` | Per-image out-of-domain scores with threshold, p-values and CSV, or dataset-level nFRD |
| `frd_nearest_reference` | Assign each image to the nearest of 2–10 labelled reference sets |
| `frd_compare_pairs` | Per-image and per-feature changes between paired images |
| `frd_save_stats` | Save one set's statistics to `.npz` |
| `frd_job_status`, `frd_cancel_job` | Follow or stop long jobs |
| `frd_check_setup` | Find the FRD environment or get install commands |

Works with folders of 2D PNG, JPG, TIFF or BMP images and 3D NIfTI (`.nii.gz`) volumes, optionally with masks.

There are two editions with the same skill:

- **Full plugin** (this `main` branch): the tools above come from a local MCP server that runs on your computer, with background jobs, progress and cancelling.
- **Skill-only edition** (the [`directory`](https://github.com/RichardObi/frd-score-claude-plugin/tree/directory) branch, listed in Claude's plugin directory): no server; Claude runs the same seven tools as Python functions (same names, arguments and results, from `skills/frd-score/references/python-helpers.md`) in its shell on your computer or in its code sandbox.

## Install

- **Full plugin in Claude Code:**

  ```bash
  /plugin install frd-score --marketplace RichardObi/frd-score-claude-plugin
  ```

  On Claude Code versions before 2.1.275, run `/plugin marketplace add RichardObi/frd-score-claude-plugin` and then `/plugin install frd-score@frd-score`.
- **Skill-only edition in Claude (claude.ai, Desktop) or Claude Code:** find **FRD: Fréchet Radiomic Distance** in the plugin directory once the listing is live.

## Setup

The plugin's server needs only Python 3.8+ (`python3` on your PATH). The FRD calculation runs in a separate Python 3.10+ environment with [frd-score](https://github.com/RichardObi/frd-score) and [pyradiomics](https://github.com/AIM-Harvard/pyradiomics). Ask Claude to check the FRD setup: it shows the exact commands and asks before running them. The recommended setup is:

```bash
python3 -m venv ~/.frd-score/venv
~/.frd-score/venv/bin/python -m pip install "frd-score==1.0.1" \
  "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" \
  matplotlib scikit-learn
```

or, without compiling, `conda create -n frd -c conda-forge python=3.12 frd-score matplotlib scikit-learn`.

**Settings (optional):** *Python for FRD* points the plugin at a specific interpreter; *Output folder* sets where plots and CSVs go. By default the server finds `~/.frd-score/venv`, a conda environment named `frd`, or `python3` on PATH, and writes to `frd_outputs` in your project (or `~/frd-score-outputs`).

On Windows, `python3` can be a Microsoft Store alias that does nothing. Install Python from the Microsoft Store, or turn off the `python3.exe` App Execution Alias after installing from python.org.

## Data and privacy

- **Nothing leaves your computer.** The server reads the folders you name and computes FRD locally. It makes no network requests, sends no data anywhere, and collects no telemetry.
- **What it writes:** each run's plots and CSVs go to their own new folder under the output folder above, and `.npz` files go only to paths you give. It never writes into your data folders, and never overwrites or deletes files.
- **Installing the FRD environment** downloads packages from PyPI and GitHub (or conda-forge). This only happens if you, or Claude with your permission, run the install commands.
- **Skill-only edition:** Claude runs frd-score where its shell runs. In Claude Code or with a shell on your computer, images stay on your computer; in a cloud code sandbox (claude.ai), images must be uploaded to the conversation first, and Claude says so before asking. For patient data, run it on your own computer.

FRD compares image statistics. A low FRD does not show that synthetic images are anatomically correct, clinically safe, or free of memorised training data; combine it with downstream evaluation, memorisation checks and expert review.

## How it works

- **`server/frd_mcp_server.py`** is a dependency-free MCP server (JSON-RPC over stdio, standard library only). Heavy tools run as background jobs. A call waits up to `wait_seconds` (default 45, below common client time limits) and then returns a job id that Claude follows with `frd_job_status`. While it waits, the server reports progress per image, and sends MCP progress notifications if the client asks for them. Jobs queue one at a time, and cancelling stops the worker and all its child processes.
- **`server/frd_worker.py`** runs each job in the FRD environment's Python, using the frd-score library without modifying it. It adds per-image progress, records which files were actually used, keeps all outputs in the run folder, and fixes or works around these issues in frd-score 1.0.1:
  - interpretation fails with scikit-learn ≥ 1.7 (`TSNE(n_iter=…)`)
  - comparing two v1 `.npz` files can hang on features stored as NaN
  - OOD CSV file names shift against scores when an image is skipped
  - `match_sample_count` is not seeded
  - feature CSVs are written next to the user's data

  It also implements nearest-reference classification (FRD paper, Eq. 6) and paired change analysis (Sec. 6).
- **`skills/frd-score/`** teaches Claude when and how to use FRD: applications with their evidence, settings, interpretation and reporting. `references/python-helpers.md` holds the same tools as a single Python file that Claude writes and runs when the MCP server is not available, with the same fixes.

## Tests

```bash
python tests/make_test_data.py /tmp/frd-test-data        # with the FRD environment's Python
FRD_PYTHON=~/.frd-score/venv/bin/python python3 tests/mcp_smoke_test.py /tmp/frd-test-data
```

## Citation

If you use FRD in your research, please cite:

```bibtex
@article{konz2026frd,
  title   = {Fr\'{e}chet Radiomic Distance (FRD): A Versatile Metric for Comparing Medical Imaging Datasets},
  author  = {Konz, Nicholas and Osuala, Richard and Verma, Preeti and Chen, Yuwen and Gu, Hanxue and Dong, Haoyu and Chen, Yaqian and Marshall, Andrew and Garrucho, Lidia and Kushibar, Kaisar and Lang, Daniel M. and Kim, Gene S. and Grimm, Lars J. and Lewin, John M. and Duncan, James S. and Schnabel, Julia A. and Diaz, Oliver and Lekadir, Karim and Mazurowski, Maciej A.},
  journal = {Medical Image Analysis},
  volume  = {110},
  pages   = {103943},
  year    = {2026},
  doi     = {10.1016/j.media.2026.103943}
}
```

## License

Apache License 2.0, the same as frd-score. See [LICENSE](LICENSE).
