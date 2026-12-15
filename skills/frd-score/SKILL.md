---
name: frd-score
description: Compare and audit medical image datasets with the Fréchet Radiomic Distance (FRD), an interpretable radiomics-based alternative to FID/KID. Use when evaluating synthetic or translated medical images (GAN, diffusion, image-to-image translation, harmonisation, reconstruction) or ranking generators and checkpoints; detecting out-of-domain images or dataset shift between scanners, sites or protocols; screening for corrupted or adversarially perturbed images; scoring abnormality against a healthy reference; explaining which radiomic features differ between image sets or changed in paired images; choosing pretraining or source data close to a target task; or when the user mentions FRD, frd-score, RaD, radiomic distance or nFRD.
---

# Fréchet Radiomic Distance (FRD)

FRD compares two sets of medical images by extracting standardised radiomic features from every image (PyRadiomics, IBSI-compliant intensity statistics and texture matrices, on the original image and its wavelet bands, plus Laplacian-of-Gaussian filters for 3D volumes) and computing the Fréchet distance between the two feature distributions. **Lower FRD = more similar sets.** Unlike FID it needs no network trained on natural images, its features have clinical definitions, it stays stable with small sets (about 10 images and up, per the FRD paper), and in the paper it had the strongest average correlation with downstream task performance among the metrics tested (FID, KID, CMMD, RadFID) and agreed best with expert readers' realism ratings (compared with FID and RadFID).

Inputs: folders of 2D PNG, JPG, TIFF or BMP images (one format per folder) or 3D NIfTI `.nii.gz` volumes, optionally with masks. frd-score reads only the **top level** of each folder; DICOM must be converted first; colour images are converted to greyscale.

## Procedures

You compute FRD with the open-source frd-score Python package, which the user must already have installed (see "Requirement" below). You write short Python scripts and run them in your shell or code sandbox. `references/computing.md` says how: where to run (the user's computer is preferable for patient data; a cloud sandbox needs the images uploaded, so say so first), which frd-score functions to call, how to work around the known issues in frd-score 1.0.1, and how to handle long runs. Read it before the first run.

| Procedure | Use it to |
|---|---|
| `frd_inspect_inputs` | Check folders first: counts, 2D/3D, sizes, colour, mask pairing |
| `frd_compute` | FRD between a reference set and a comparison set, with the features that differ most |
| `frd_detect_ood` | Score every image against a reference domain (per-image scores, threshold, CSV) and dataset-level nFRD |
| `frd_nearest_reference` | Assign each image to the nearest of several labelled reference sets |
| `frd_compare_pairs` | Explain changes between paired images (input → output of a model or processing step) |
| `frd_save_stats` | Save one set's statistics to a file (sharing without images; see caveat) |

These six are procedures that you carry out with scripts, as the computing files describe. They are not functions of the frd-score package.

Feature extraction takes from seconds to many minutes: it grows linearly with the number of images, and 3D volumes and large images are slower. Time a few images first, tell the user what is running and roughly how long it will take, and run one large job at a time.

## Workflow

1. **Understand the question, then pick the application.** `references/applications.md` lists every use case with its evidence and the procedure to run: generator evaluation, out-of-domain detection and drift, corruption and adversarial screening, abnormality scoring, explaining differences, pretraining-data selection, challenges, segmentation QC, and use beyond radiology. Read the relevant section before running.
2. **Fix the roles.** The **reference** is what "good" or "in-domain" means (real images, training data, target domain, clean data); the comparison or test set is what is being judged. In v1 the reference defines the feature normalisation, so the order matters. If the user names the reference, use it. If neither set is the natural reference (two sites, two scanners), say which one you used; when the answer matters, run both orders. Ask about masks when the question concerns a region (tumour, organ). If nobody can answer, use whole images and say so.
3. **Inspect.** `frd_inspect_inputs` on every folder, and on each mask folder with its image folder. Resolve warnings before computing: empty folders (images in subfolders), mixed formats, 2D/3D mix, varying sizes (consider `resize_size` for 2D), colour, mask counts that differ from image counts, very different set sizes, and intensity ranges or voxel spacings that differ between the sets. Use absolute paths.
   - Check the masks too: name every empty mask before you compute.
4. **Set up baselines with the same settings.** A single FRD value has no meaning on its own. Always add at least one reference point: real vs real (two disjoint halves, or a held-out real set), the previous model or checkpoint, or before vs after processing. FRD rises as sets get smaller, so a baseline needs the same set sizes as the value you compare it with (see "Baselines of the same size" in the computing guide for the FRD value). If the user does not want a baseline, give the value, say that it has no reference point, and offer one. `frd_nearest_reference` and `frd_compare_pairs` give no FRD value; the computing guide for out-of-domain scores and pairs has their own checks.
5. **Run.** Defaults are the published FRD (v1). Keep settings identical across everything you compare and keep seed 0 for reproducibility.
6. **Interpret** with `references/interpreting-frd.md`: compare to the baselines, look at the images actually used (frd-score can skip images), and use the per-feature effect sizes (turning on `interpret` adds frd-score's plots) or `frd_compare_pairs` to say *what* differs in plain language.
   - Before you use a value, check that no feature has exploded. A v1 value far above about 20 is a sign. The computing guide for the FRD value says how to check, and what to do then.
7. **Report** the value, version and scale, the set sizes actually used, masks, non-default settings, the baseline, and the frd-score version, plus the citation (`references/interpreting-frd.md`) if it's for a paper. Say what FRD cannot show (memorisation, clinical validity).

## Settings that matter

- **Version:** v1 for new work; v0 only to compare with earlier v0 results. Never mix them.
- **Log convention:** frd-score reports log(d_F²) by default; turning on `use_paper_log` gives log(d_F) as in the paper's Eq. 3 (exactly half). Say which one you report.
- **Masks:** restrict features to a region. The paper's validation used whole images; report masked and whole-image values side by side. frd-score pairs masks with images by sorted file name and skips masks with one voxel or fewer (report the images found and used).
- **`match_sample_count`:** when one set is more than about twice as large as the other (a rule of thumb). **`means_only`:** only for very small sets, and say it is not standard FRD.
- **Image preparation:** FRD responds to export settings. A plain brightness change can move FRD more than a real texture difference, so both sets need the same bit depth, windowing or normalisation, and DICOM conversion (`references/interpreting-frd.md`, "Intensity scale").
- **`resize_size`:** speeds up large 2D images and harmonises sizes; texture features depend on it, so use one value everywhere.
- **Saved statistics files:** each set is normalised by itself, so comparing two statistics files misses shifts in feature means. Prefer folders whenever both sets are available.

## Requirement

This skill installs nothing. FRD needs the frd-score package and pyradiomics in the Python you run.

- Check first that both can be loaded (`references/computing.md`, "Requirement").
- If they don't, tell the user what is missing, and that the plugin's page in the directory says what to install before use. Then stop: do not compute or estimate FRD another way.
- Without frd-score you can still help plan the comparison (roles, baselines, masks, image preparation) and interpret results the user already has.
- Installing is the user's decision. Install only if the user explicitly asks you to.

## Things to tell the user

- Where the images are processed: on their computer, or in the chat's cloud sandbox if they uploaded them.
- FRD is a research tool for comparing image datasets. It is not a medical device, and its scores are not a diagnosis.
- FRD measures similarity of radiomic feature distributions. A generator that copies its training data scores well; low FRD is not proof of anatomical correctness, clinical safety or privacy. Pair it with downstream evaluation, memorisation checks and expert review for anything consequential.
