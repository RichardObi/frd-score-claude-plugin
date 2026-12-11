# FRD: Fréchet Radiomic Distance for Claude (skill-only edition)

Compare and audit medical image datasets with the [Fréchet Radiomic Distance (FRD)](https://richardobi.github.io/frd/), right from a conversation with Claude. FRD measures how similar two sets of medical images are using standardised, interpretable radiomic features instead of features learned on natural images. In its evaluation it had the strongest average correlation with downstream task performance of the metrics tested (FID, KID, CMMD, RadFID), agreed best with expert readers' ratings of realism, and stayed stable with small datasets ([Konz, Osuala et al., *Medical Image Analysis*, 2026](https://doi.org/10.1016/j.media.2026.103943)).

This is the edition listed in Claude's plugin directory: a skill that teaches Claude to run the open-source frd-score library.

## What you can do with it

- **Evaluate generative models.** Score synthetic, translated, reconstructed or harmonised images against real ones; rank models and checkpoints; restrict the comparison to a tumour or organ with masks.
- **Detect out-of-domain data and drift.** Flag images from a new scanner, site or protocol, get a dataset-level score (nFRD) for an incoming dataset, and track drift over time.
- **Screen for corrupted or adversarial inputs.** FRD separated FGSM-attacked image sets from clean ones in almost all cases across seven medical datasets, and Mahmoud et al. (MIDL 2026) found that attacks constrained to keep FRD low largely failed.
- **Score abnormality** against a healthy reference, or assign images to the nearest of several labelled reference sets.
- **Explain differences.** See which radiomic features (intensity, texture, fine or coarse scale) differ between two image sets, or changed between paired inputs and outputs of a model, and which images changed most.
- **Choose pretraining or source data** that is closest to a target task.

Claude knows the evidence and the right settings for each case (`skills/frd-score/references/applications.md`), sets up fair baselines, and explains results in plain language.

## How it works

The skill teaches Claude when and how to use FRD. To compute it, Claude uses the open-source frd-score Python package: it writes short Python scripts, runs them in its shell or code sandbox, and saves each script with its results so you can repeat or audit the run. The skill describes these procedures:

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

## Where to get it

Find **FRD: Fréchet Radiomic Distance** in Claude's plugin directory.

## What FRD needs

Python 3.10 or newer with the frd-score package and pyradiomics. The [frd-score documentation](https://github.com/RichardObi/frd-score#installation) explains how to set them up. Claude checks what is installed and asks you before installing anything on your computer.

## Data and privacy

- **The plugin itself sends nothing anywhere.** It contains only instructions for Claude (Markdown) and a manifest (JSON); no server, no scripts, no telemetry.
- **Where your images are processed** depends on where Claude's shell runs. In Claude Code, or in Claude with a shell on your computer, frd-score reads your folders on your computer and nothing is uploaded. In a cloud code sandbox (for example claude.ai), images must be uploaded to the conversation first; Claude tells you this before asking. For patient data, run it on your own computer.
- **What it writes:** each run's results, plots and CSVs go to their own new folder under frd_outputs in the working folder (or a folder you choose), and saved statistics go only to file names you give. Nothing is written into your data folders, and nothing is overwritten or deleted.
- **Installing frd-score** fetches packages from the internet. This only happens if you install it yourself, or Claude does with your permission.

FRD compares image statistics. A low FRD does not show that synthetic images are anatomically correct, clinically safe, or free of memorised training data; combine it with downstream evaluation, memorisation checks and expert review.

## Citation

If you use FRD in your research, please cite: Konz N., Osuala R., Verma P., Chen Y., Gu H., Dong H., Chen Y., Marshall A., Garrucho L., Kushibar K., Lang D. M., Kim G. S., Grimm L. J., Lewin J. M., Duncan J. S., Schnabel J. A., Diaz O., Lekadir K., Mazurowski M. A. *Fréchet Radiomic Distance (FRD): A Versatile Metric for Comparing Medical Imaging Datasets.* Medical Image Analysis 110 (2026) 103943. [doi:10.1016/j.media.2026.103943](https://doi.org/10.1016/j.media.2026.103943)

## License

Apache License 2.0, the same as frd-score.
