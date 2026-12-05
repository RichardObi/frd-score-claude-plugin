---
name: frd-score
description: Compare and audit medical image datasets with the Fréchet Radiomic Distance (FRD), an interpretable radiomics-based alternative to FID/KID. Use when evaluating synthetic or translated medical images (GAN, diffusion, image-to-image translation, harmonisation, reconstruction) or ranking generators and checkpoints; detecting out-of-domain images or dataset shift between scanners, sites or protocols; screening for corrupted or adversarially perturbed images; scoring abnormality against a healthy reference; explaining which radiomic features differ between image sets or changed in paired images; choosing pretraining or source data close to a target task; or when the user mentions FRD, frd-score, RaD, radiomic distance or nFRD.
---

# Fréchet Radiomic Distance (FRD)

FRD compares two sets of medical images by extracting standardised radiomic features (PyRadiomics, IBSI-compliant: intensity statistics and texture matrices, on the original image and wavelet-filtered versions; about 464 features in v1) from every image, and computing the Fréchet distance between the two feature distributions. **Lower FRD = more similar sets.** Unlike FID it needs no network trained on natural images, its features have clinical definitions, it stays stable with small sets (about 10 images and up, per the FRD paper), and in the paper it had the strongest average correlation with downstream task performance among the metrics tested (FID, KID, CMMD, RadFID) and agreed best with expert readers' realism ratings (compared with FID and RadFID).

Inputs: folders of 2D PNG, JPG, TIFF or BMP images (one format per folder) or 3D NIfTI `.nii.gz` volumes, optionally with masks. frd-score reads only the **top level** of each folder; DICOM must be converted first; colour images are converted to greyscale.

## Tools (this plugin's `frd-score` MCP server)

| Tool | Use it to |
|---|---|
| `frd_inspect_inputs` | Check folders first: counts, 2D/3D, sizes, colour, mask pairing |
| `frd_compute` | FRD between a reference set and a comparison set; `interpret: true` explains the difference |
| `frd_detect_ood` | Score every image against a reference domain (per-image scores, threshold, CSV) or get dataset-level nFRD |
| `frd_nearest_reference` | Assign each image to the nearest of several labelled reference sets |
| `frd_compare_pairs` | Explain changes between paired images (input → output of a model or processing step) |
| `frd_save_stats` | Save one set's statistics to `.npz` (sharing without images; see caveat) |
| `frd_job_status`, `frd_cancel_job` | Follow or stop long jobs |
| `frd_check_setup` | Find the FRD Python environment or get install commands |

The tools run in Claude Code and in Cowork on the user's computer; images never leave it. Without the tools (e.g. claude.ai chat), run the library in the code sandbox: `references/cli-fallback.md`.

**Long jobs.** Feature extraction takes from seconds to many minutes (it grows linearly with the number of images; 3D volumes and large images are slower). Heavy tools wait `wait_seconds` (default 45) and then return a `job_id` with progress; call `frd_job_status(job_id)` to keep waiting, and tell the user what is running. Don't start several large jobs at once: they queue.

## Workflow

1. **Understand the question, then pick the application.** `references/applications.md` lists every use case with its evidence and exact tool calls: generator evaluation, out-of-domain detection and drift, corruption and adversarial screening, abnormality scoring, explaining differences, pretraining-data selection, challenges, segmentation QC, and use beyond radiology. Read the relevant section before running.
2. **Fix the roles.** The **reference** is what "good" or "in-domain" means (real images, training data, target domain, clean data); the comparison or test set is what is being judged. In v1 the reference defines the feature normalisation, so the order matters. Ask about masks when the question concerns a region (tumour, organ).
3. **Inspect.** `frd_inspect_inputs` on every folder (with `mask_pairs`). Resolve warnings before computing: empty folders (images in subfolders), mixed formats, 2D/3D mix, varying sizes (consider `resize_size` for 2D), colour, very different set sizes. Use absolute paths.
4. **Set up baselines with the same settings.** A single FRD value has no meaning on its own. Always add at least one reference point: real vs real (two disjoint halves, or a held-out real set), the previous model or checkpoint, or before vs after processing.
5. **Run.** Defaults are the published FRD (v1). Keep settings identical across everything you compare and keep the default `seed` for reproducibility.
6. **Interpret** with `references/interpreting-frd.md`: compare to the baselines, look at `images_used` (frd-score can skip images), and use `interpret: true` or `frd_compare_pairs` to say *what* differs in plain language.
7. **Report** the value, version and scale, the set sizes actually used, masks, non-default settings, the baseline, and the frd-score version, plus the citation from the tool result if it's for a paper. Say what FRD cannot show (memorisation, clinical validity).

## Settings that matter

- **Version:** v1 for new work; v0 only to compare with earlier v0 results. Never mix them.
- **Log convention:** frd-score reports log(d_F²) by default; `use_paper_log: true` gives log(d_F) as in the paper's Eq. 3 (exactly half). Say which one you report.
- **Masks:** restrict features to a region. The paper's validation used whole images; report masked and whole-image values side by side. frd-score pairs masks with images by sorted file name and skips masks with one voxel or fewer (reported under `images_used`).
- **`match_sample_count`:** when set sizes differ a lot. **`means_only`:** only for very small sets, and say it is not standard FRD.
- **`resize_size`:** speeds up large 2D images and harmonises sizes; texture features depend on it, so use one value everywhere.
- **`.npz` statistics:** each set is normalised by itself, so `.npz`-vs-`.npz` FRD misses shifts in feature means. Prefer folders whenever both sets are available.

## Setup

If a tool reports no FRD environment, call `frd_check_setup`, show the user the install options it returns, and **ask before running them** (they download packages and create an environment). Details and troubleshooting: `references/setup.md`.

## Things to tell the user

- Images are read locally; nothing is uploaded.
- FRD measures similarity of radiomic feature distributions. A generator that copies its training data scores well; low FRD is not proof of anatomical correctness, clinical safety or privacy. Pair it with downstream evaluation, memorisation checks and expert review for anything consequential.
