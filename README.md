# FRD: Fréchet Radiomic Distance for Claude (skill-only edition)

Compare and audit medical image datasets with the [Fréchet Radiomic Distance (FRD)](https://richardobi.github.io/frd/), right from a conversation with Claude. FRD measures how similar two sets of medical images are using standardised, interpretable radiomic features instead of features learned on natural images. In its evaluation it had the strongest average correlation with downstream task performance of the metrics tested (FID, KID, CMMD, RadFID), agreed best with expert readers' ratings of realism, and stayed stable with small datasets ([Konz, Osuala et al., *Medical Image Analysis*, 2026](https://doi.org/10.1016/j.media.2026.103943)).

This branch is the edition listed in Claude's plugin directory: a skill, with no server. The [full plugin](https://github.com/RichardObi/frd-score-claude-plugin) on the `main` branch adds a local MCP server with background jobs, progress and cancelling, for Claude Code.

## What you can do with it

- **Evaluate generative models.** Score synthetic, translated, reconstructed or harmonised images against real ones; rank models and checkpoints; restrict the comparison to a tumour or organ with masks.
- **Detect out-of-domain data and drift.** Flag images from a new scanner, site or protocol, get a dataset-level score (nFRD) for an incoming dataset, and track drift over time.
- **Screen for corrupted or adversarial inputs.** FRD separated FGSM-attacked image sets from clean ones in almost all cases across seven medical datasets, and Mahmoud et al. (MIDL 2026) found that attacks constrained to keep FRD low largely failed.
- **Score abnormality** against a healthy reference, or assign images to the nearest of several labelled reference sets.
- **Explain differences.** See which radiomic features (intensity, texture, fine or coarse scale) differ between two image sets, or changed between paired inputs and outputs of a model, and which images changed most.
- **Choose pretraining or source data** that is closest to a target task.

Claude knows the evidence and the right settings for each case (`skills/frd-score/references/applications.md`), sets up fair baselines, and explains results in plain language.

## How it works

The skill teaches Claude when and how to use FRD. To compute it, Claude installs the open-source [frd-score](https://github.com/RichardObi/frd-score) library (after asking you, on your computer) and runs seven tools as Python functions in its shell or code sandbox:

| Tool | What it does |
|---|---|
| `frd_inspect_inputs` | Pre-flight check: image counts, 2D/3D, sizes, colour, mask pairing |
| `frd_compute` | FRD between a reference and a comparison set, with the features that differ most |
| `frd_detect_ood` | Per-image out-of-domain scores with threshold, p-values and CSV, and dataset-level nFRD |
| `frd_nearest_reference` | Assign each image to the nearest of several labelled reference sets |
| `frd_compare_pairs` | Per-image and per-feature changes between paired images |
| `frd_save_stats` | Save one set's statistics to `.npz` |
| `frd_check_setup` | Check the FRD environment |

The functions are in `skills/frd-score/references/python-helpers.md`. They give the published FRD values (computed by frd-score itself) and fix or work around these issues in frd-score 1.0.1: interpretation with scikit-learn 1.7 or newer, comparing two `.npz` files with NaN features, OOD file names that shift when images are skipped, unseeded sample matching, feature CSVs written next to your data, and mask folders whose counts don't match.

Works with folders of 2D PNG, JPG, TIFF or BMP images and 3D NIfTI (`.nii.gz`) volumes, optionally with masks.

## Install

Find **FRD: Fréchet Radiomic Distance** in Claude's plugin directory. In Claude Code you can instead install the full plugin from the `main` branch, which adds the local MCP server:

```bash
/plugin install frd-score --marketplace RichardObi/frd-score-claude-plugin
```

## Setup

FRD needs Python 3.10+ with frd-score and pyradiomics. Claude checks for them and shows the commands before installing anything on your computer. The recommended setup is:

```bash
python3 -m venv ~/.frd-score/venv
~/.frd-score/venv/bin/python -m pip install "frd-score==1.0.1" \
  "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" \
  matplotlib scikit-learn
```

or, without compiling:

```bash
conda create -y -n frd -c conda-forge python=3.12 frd-score matplotlib scikit-learn
```

## Data and privacy

- **The plugin itself sends nothing anywhere.** It contains only instructions for Claude (Markdown) and a manifest (JSON); no server, no scripts, no telemetry.
- **Where your images are processed** depends on where Claude's shell runs. In Claude Code, or in Claude with a shell on your computer, frd-score reads your folders on your computer and nothing is uploaded. In a cloud code sandbox (for example claude.ai), images must be uploaded to the conversation first; Claude tells you this before asking. For patient data, run it on your own computer.
- **What it writes:** each run's results, plots and CSVs go to their own new folder under `frd_outputs` in the working folder (or a folder you choose), and `.npz` files go only to paths you give. Nothing is written into your data folders, and nothing is overwritten or deleted.
- **Installing frd-score** downloads packages from PyPI and GitHub (or conda-forge). This only happens if you, or Claude with your permission, run the install commands.

FRD compares image statistics. A low FRD does not show that synthetic images are anatomically correct, clinically safe, or free of memorised training data; combine it with downstream evaluation, memorisation checks and expert review.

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
