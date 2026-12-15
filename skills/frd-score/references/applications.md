# What FRD is used for, and how to run each case

Each entry says what the evidence is, which procedure to run, and how to read the result. "Shown" means a published experiment; "suggested" means proposed but not yet validated, which you should say when you use it. Procedures are written as a name with its inputs in words, for example `frd_compute(reference = ..., comparison = ...)`. These are not functions of the frd-score package: `computing.md` says how to carry out each one. `frd_detect_ood` always reports nFRD too.

Main sources: the FRD paper, Konz et al. 2026 (Medical Image Analysis 110, 103943) (published version of arXiv 2412.01496; the arXiv v1 was titled "RaD"), and the work that builds on it.

## Contents

1. Evaluating generative models (synthesis, translation, reconstruction)
2. Out-of-domain detection and dataset shift
3. Robustness: corruptions and adversarial attacks
4. Abnormality and anomaly scoring
5. Explaining what differs, and what a model changed
6. Choosing pretraining or source data
7. Benchmarks and challenges
8. Segmentation quality control
9. Beyond radiology
10. What FRD cannot tell you

---

## 1. Evaluating generative models

**Image-to-image translation (shown).** Across six translation models and four datasets (breast MRI scanners, brain MRI sequences, lumbar spine MRI→CT, abdominal CT→MRI), FRD had the strongest average correlation with downstream task performance of all metrics tested (Pearson r = −0.43, versus −0.36 for RadFID and −0.17 for FID and KID). For segmentation tasks alone (excluding the hardest dataset) FRD reached r = −0.58, second to RadFID (−0.70) and well ahead of FID (−0.34) and KID (−0.42). FID, KID and CMMD ranked a model best for lumbar spine even though it destroyed bone structure; FRD did not (Konz et al. 2026 (Medical Image Analysis 110, 103943), Sec. 4.2).

**Unconditional generation (shown).** FRD identified the lower-quality of two StyleGAN2 checkpoints on all four datasets tested (Sec. 4.3). Use it to rank checkpoints and architectures, or to pick when to stop training.

**Agreement with expert readers (shown).** For synthetic mammograms rated for realism by three expert readers, FRD correlated best with their ratings among FRD, FRD v0, FID and RadFID (linear r ≈ −0.65); FID and RadFID were anticorrelated with the readers (Sec. 5.1).

**How to run it**
- `frd_compute(reference = real target-domain images, comparison = generated or translated images)`, one call per model or checkpoint, same reference, same settings, same number of images (or `match_sample_count`).
- Always add a real-vs-real baseline (two disjoint halves of the real set, or a held-out real set): it shows how low FRD can get for this data. Give it the same set sizes as the comparison (see "Baselines of the same size" in the computing guide for the FRD value).
- For the region that matters clinically (a tumour, an organ), add a masked run, with a mask folder for each image folder. Region-restricted FRD is used in practice (for example the MAMA-SYNTH challenge, below) but the FRD paper's validation is whole-image, so report both.
- Read the per-feature effect sizes to see which features drive the gap (texture? intensity? fine scale?); turn on `interpret` for plots.
- 3D models: pass folders of `.nii.gz` volumes; FRD runs in 3D.

## 2. Out-of-domain detection and dataset shift

**Image-level (shown).** Scoring each test image by its distance to the mean radiomic features of a reference (in-domain) set separated in-domain from out-of-domain test images with an average AUC of 0.94, versus 0.79 with ImageNet features and 0.74 with RadImageNet features. On a subtle scanner shift (breast MRI, Siemens vs GE) it reached AUC 1.00 where learned features were near or below chance (Konz et al. 2026, Sec. 4.1, Table 2). A practical threshold is the 95th percentile of reference scores (Eq. 5, Algorithm 1). Images flagged this way usually also had worse downstream performance (Sec. 4.1.1).

**Dataset-level (shown, described as preliminary by the authors).** nFRD summarises whether a whole incoming dataset (for example from another hospital) is out of domain, from 0 (indistinguishable) to 1 (fully separable) (Sec. 4.1.2).

**Monitoring over time (suggested).** The authors propose using FRD to detect gradual drift of newly acquired data from a model's training set, signalling when fine-tuning may be needed (Sec. 7).

**How to run it**
- One image at a time: `frd_detect_ood(reference = training or in-domain data, test = new data)`. Lead with frd-score's default threshold rule; the "counting" rule is the paper's empirical 95th-percentile rule, which you can give next to it. With 50+ reference images also hold out reference images for the threshold (`use_val_set`). Expect about 5% of genuinely in-domain images to be flagged by chance; report the fraction flagged against that.
- Whole dataset: the nFRD that `frd_detect_ood` reports, and `frd_compute` against the same reference for a distance you can track. For two sites or scanners, add each site's own baseline of halves, and say which site you used as the reference.
- Drift: compute both for each new batch (week, month, scanner update) against a fixed reference, and plot them over time.

## 3. Robustness: corruptions and adversarial attacks

**Image corruptions (shown).** When translated images were blurred or sharpened, the change in FRD tracked the change in downstream segmentation performance more consistently than FID, KID, CMMD or RadFID across datasets (Konz et al. 2026, Sec. 5.4).

**Adversarial attacks: detection (shown).** FGSM attacks on classifiers (ResNet-18, VGG-13) for seven datasets (brain and prostate MRI, breast MRI, brain CT, chest, musculoskeletal and knee X-ray) were practically invisible, yet FRD between a clean reference set and the attacked set separated attacked from clean images in almost all cases, typically increased with attack strength, and was typically more sensitive than almost all other metrics to the weakest attacks (ε = 1/255) (Sec. 5.5).

**Adversarial attacks: FRD as a plausibility constraint (shown, dermatology).** Mahmoud et al. 2026 (MIDL 2026, Proceedings of Machine Learning Research volume 315) measured each perturbed image's radiomic distance to a batch of clean images on dermoscopic and clinical skin images (HAM10000, Dermofit, Derm7pt) with dermatology and CLIP encoders. Standard pixel-space attacks (FGSM, PGD) drove FRD to extreme values (up to about 10⁹). Low-frequency (DCT) versions of these attacks stayed far lower (about 12 to 146) and were less effective; the black-box SimBA attack also stayed in that range (about 112 to 175) while still lowering accuracy substantially, so an effective attack does not always produce an extreme FRD. When a gradient-free optimiser was forced to keep FRD very low (≤ 0.05), attacks mostly failed to change predictions, which the authors read as radiomic consistency acting as an intrinsic defence. Some FRD-constrained perturbations still caused up to 22% misclassification or a 22% Dice drop for some model-dataset pairs. Their FRD is the raw distance (no log) of one image against a reference batch, so its values are not on the scale of `frd_compute`.

**How to run it**
- Suspect batch: `frd_compute(reference = clean data the model was trained or validated on, comparison = the batch)`, plus a clean-vs-clean baseline of the same size. A clearly higher value is a warning sign.
- One image at a time: `frd_detect_ood(reference = clean data, test = incoming images)`; flagged images are candidates for review. This per-image score corresponds to the single-image-vs-reference-batch distance used by Mahmoud et al.
- Corruption sensitivity: compare FRD(reference, clean outputs) with FRD(reference, corrupted outputs); the ratio says how much the corruption moved the images.
- Say the limits: smooth, low-frequency perturbations move FRD much less than pixel-space noise; a threshold must be calibrated on clean data from the same source; and none of this is a certified defence.

## 4. Abnormality and anomaly scoring

**Shown (one dataset).** On single-breast DCE-MRI images (MAMA-MIA), the distance of a test image to a reference set of healthy breasts predicted abnormality with AUC 0.950; with reference sets of both healthy and cancer cases, assigning each image to the nearer set gave AUC 0.989 (Konz et al. 2026, Sec. 4.4, Eq. 6).

**How to run it**
- Healthy reference only: `frd_detect_ood(reference = healthy, test = cases)`; use each image's score (in the CSV) as the abnormality score.
- Labelled references: `frd_nearest_reference(references = {"healthy": ..., "abnormal": ...}, test = cases)`. With known test labels, compute AUC from the CSV (for example the distance to healthy minus the distance to abnormal).
- Present this as a transparent baseline from one breast MRI study, not a validated diagnostic tool. Never present a score as a diagnosis of a patient.

## 5. Explaining what differs, and what a model changed

**Shown.** Because radiomic features have standard definitions (IBSI-compliant), FRD can answer questions learned features cannot: which features changed most between two image distributions, whether a few features dominate (for an MRI→CT translation model, 37 of about 500 features accounted for half of the total change), and which images changed most or least (Konz et al. 2026, Sec. 6). The authors note the same analysis applies to any two image distributions, for example comparing translation models or characterising the domain shift between two datasets.

**How to run it**
- Two unpaired sets (two scanners, real vs synthetic): `frd_compute` with `interpret` turned on. Read the top changed features (signed effect sizes), the number of features that carry half of the total change, and the share by feature class, and look at the t-SNE plot.
- Paired images (input → output of translation, harmonisation, denoising, super-resolution, reconstruction, augmentation, or an inpainting step): `frd_compare_pairs(source, output)`, which matches files by name. It returns the most and least changed images and the features that changed most. Look at the most-changed images yourself, or show them to the user: the FRD paper found that its most-changed images had distinct anatomical differences.

## 6. Choosing pretraining or source data

**Shown.** For the MRI-CORE foundation model, FRD between the pretraining set and each downstream evaluation set was strongly correlated with how much pretraining helped over the initial SAM weights, across ten segmentation tasks (Spearman r = −0.721 zero-shot, −0.842 few-shot): the closer the data, the larger the gain (reported in Konz et al. 2026, Sec. 7).

**How to run it.** `frd_compute(reference = target-task images, comparison = each candidate pretraining or source dataset)`, same settings and comparable sizes; rank candidates by FRD. Treat the ranking as a prior to test, not a guarantee.

## 7. Benchmarks and challenges

**In use.** The MAMA-SYNTH challenge (virtual contrast-enhanced breast MRI) uses FRD as one of eight official ranking metrics, in its tumour-region group alongside tumour SSIM (Yoshimoto 2026 (arXiv 2609.22397)). In that participant's experiments on a five-case development cohort, FRD moved by about 2% between candidate methods while LPIPS moved by about 20%, and sharpening that improved LPIPS made FRD slightly worse: FRD and perceptual metrics can disagree.

**How to run it.** Use the challenge's exact protocol (whole image vs region, 2D vs 3D, version, sample sizes) and report the frd-score version and settings; otherwise values are not comparable with the leaderboard.

## 8. Segmentation quality control

**Mixed evidence.** In post-hoc segmentation failure detection on 3D prostate and hippocampus MRI, whole-image radiomic out-of-domain scores built on the FRD feature set (L2 distance as suggested by the FRD authors, and a Mahalanobis variant) were included as baselines. They looked competitive when cases from several sites were pooled, partly because they rank sites by difficulty, but within a site they were weaker than shape features of the predicted mask and than registration- or ensemble-based methods (Joham et al. 2026 (arXiv 2611.30582)).

**Suggested.** The FRD authors propose comparing radiomic features inside a gold-standard mask with those inside candidate annotations to quantify inter- and intra-observer variability and its effect on radiomic biomarkers (Konz et al. 2026, Sec. 7).

**How to run it.** Use `frd_detect_ood` on whole images as a screening signal for unusual inputs, not as a substitute for mask-based quality checks. For annotation variability (experimental): `frd_compute` on the same image folder twice, with the gold-standard masks for the reference and the candidate masks for the comparison.

## 9. Beyond radiology

- **Dermatology (used).** Mahmoud et al. 2026 applied FRD to skin-lesion photographs (section 3). The FRD paper notes radiomic features already work for dermatology and considers FRD directly applicable there.
- **Pathology (suggested, needs adaptation).** The FRD authors expect histopathology and cytopathology to need pathomics features (cell morphology, density, spatial relations) rather than radiomics, that is a "Fréchet Pathomic Distance".
- **Video, ultrasound, multimodal and text-to-image models (suggested).** Proposed as future applications in the FRD paper, not yet evaluated.
- **Natural (non-medical) images.** Not evaluated in any of these sources. FRD will compute a number, but say it is unvalidated there.
- **Colour.** frd-score converts colour images to greyscale luminance, so FRD only sees luminance texture and intensity, not hue. For colour-dependent domains (dermatology, pathology, endoscopy), say so, and consider a separate colour comparison.

## 10. What FRD cannot tell you

- **Memorisation and privacy.** FRD compares distributions, so a generator that copies its training images gets an excellent FRD. Pair it with nearest-neighbour or copy detection against the training set before claiming synthetic data is privacy-safe.
- **Clinical validity.** A low FRD says the radiomic feature distributions match, not that images are anatomically correct or safe to use. Pair it with downstream task evaluation and expert review.
- **Absolute meaning.** Values only mean something relative to other values computed against the same reference set with the same settings (the authors stress this too). There is no universal "good" threshold.
- **Diversity.** A set that covers only part of the reference distribution can still score well on some metrics; look at the t-SNE plot and per-image scores, not just one number.
