# FRD: Fréchet Radiomic Distance for Claude (skill-only edition)

Compare and audit medical image datasets with the [Fréchet Radiomic Distance (FRD)](https://richardobi.github.io/frd/), right from a conversation with Claude. FRD measures how similar two sets of medical images are using standardised, interpretable radiomic features instead of features learned on natural images. In its evaluation it had the strongest average correlation with downstream task performance of the metrics tested (FID, KID, CMMD, RadFID), agreed best with expert readers' ratings of realism, and stayed stable with small datasets ([Konz, Osuala et al., *Medical Image Analysis*, 2026](https://doi.org/10.1016/j.media.2026.103943)).

This plugin is a skill: instructions that teach Claude when and how to use FRD. It contains no code and installs nothing. It needs the open-source frd-score Python package, which you install yourself (see "Before you start").

## What you can do with it

- **Evaluate generative models.** Score synthetic, translated, reconstructed or harmonised images against real ones; rank models and checkpoints; restrict the comparison to a tumour or organ with masks.
- **Detect out-of-domain data and drift.** Flag images from a new scanner, site or protocol, get a dataset-level score (nFRD) for an incoming dataset, and track drift over time.
- **Screen for corrupted or adversarial inputs.** FRD separated FGSM-attacked image sets from clean ones in almost all cases across seven medical datasets, and Mahmoud et al. (MIDL 2026) found that attacks constrained to keep FRD low largely failed.
- **Score abnormality** against a healthy reference, or assign images to the nearest of several labelled reference sets.
- **Explain differences.** See which radiomic features (intensity, texture, fine or coarse scale) differ between two image sets, or changed between paired inputs and outputs of a model, and which images changed most.
- **Choose pretraining or source data** that is closest to a target task.

Claude knows the evidence and the right settings for each case (`skills/frd-score/references/applications.md`), sets up fair baselines, and explains results in plain language.

## How it works

The skill teaches Claude when and how to use FRD, and how to compute it with the frd-score package you have installed. The skill describes these procedures:

| Procedure | What it does |
|---|---|
| `frd_inspect_inputs` | Pre-flight check: image counts, 2D/3D, sizes, colour, mask pairing |
| `frd_compute` | FRD between a reference and a comparison set, with the features that differ most |
| `frd_detect_ood` | Per-image out-of-domain scores with threshold, p-values and CSV, and dataset-level nFRD |
| `frd_nearest_reference` | Assign each image to the nearest of several labelled reference sets |
| `frd_compare_pairs` | Per-image and per-feature changes between paired images |
| `frd_save_stats` | Save one set's statistics to a file |

The published FRD value always comes from frd-score itself. The skill also tells Claude how to avoid known issues in frd-score 1.0.1:
- interpretation plots with scikit-learn 1.7 or newer;
- comparing two saved statistics files with NaN features;
- OOD file names that shift when images are skipped;
- unseeded sample matching;
- feature CSVs written next to your data;
- mask folders whose counts don't match.

It also tells Claude to check that both image sets were exported the same way (bit depth, windowing, normalisation), because a plain brightness difference can move FRD more than a real texture difference.

Works with folders of 2D PNG, JPG, TIFF or BMP images and 3D NIfTI volumes, optionally with masks.

## Before you start

Install frd-score and pyradiomics yourself, in Python 3.10 or newer. The [frd-score documentation](https://github.com/RichardObi/frd-score#installation) explains how.

The skill does not install them. If they are missing, Claude tells you so and stops; it does not compute FRD another way. If you would like Claude to install them for you, ask it to.

## What Claude runs

When you ask for an FRD analysis, Claude:

- **Writes and runs short Python scripts** that call frd-score, in its shell or code sandbox, under the permissions you have given it.
- **Reads** the image and mask folders you name.
- **Writes** each run's results, plots, CSV files and the script it ran into a new folder under frd_outputs in the working folder, or a folder you choose.
- **Does not** send your images anywhere, change or delete your data, or fetch instructions from the internet.

## Where to get it

Find **FRD: Fréchet Radiomic Distance** in Claude's plugin directory.

## Data and privacy

- **The plugin itself sends nothing anywhere.** It contains only instructions for Claude (Markdown) and a manifest (JSON); no server, no scripts, no telemetry.
- **Where your images are processed** depends on where Claude's shell runs. In Claude Code, or in Claude with a shell on your computer, frd-score reads your folders on your computer and nothing is uploaded. In a cloud code sandbox (for example in the Claude web app), images must be uploaded to the conversation first; Claude tells you this before asking. For patient data, run it on your own computer.
- **What it writes:** each run's results go to their own new folder (see "What Claude runs"), and saved statistics go only to file names you give. Nothing is written into your data folders, and nothing is overwritten or deleted.
- **Installing frd-score** fetches packages from the internet. The skill never does this. It happens only if you install frd-score yourself or ask Claude to.

FRD is a research tool for comparing image datasets. It is not a medical device, and its scores are not a diagnosis. A low FRD does not show that synthetic images are anatomically correct, clinically safe, or free of memorised training data; combine it with downstream evaluation, memorisation checks and expert review.

## Citation

If you use FRD in your research, please cite: Konz N., Osuala R., Verma P., Chen Y., Gu H., Dong H., Chen Y., Marshall A., Garrucho L., Kushibar K., Lang D. M., Kim G. S., Grimm L. J., Lewin J. M., Duncan J. S., Schnabel J. A., Diaz O., Lekadir K., Mazurowski M. A. *Fréchet Radiomic Distance (FRD): A Versatile Metric for Comparing Medical Imaging Datasets.* Medical Image Analysis 110 (2026) 103943. [doi:10.1016/j.media.2026.103943](https://doi.org/10.1016/j.media.2026.103943)

## License

Apache License 2.0, the same as frd-score.
