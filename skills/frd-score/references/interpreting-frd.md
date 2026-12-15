# Interpreting FRD results

## What the number means

- **Lower is more similar.** FRD is a distance between two radiomic feature distributions.
- **v1 values are log-transformed.** By default frd-score reports `log(d_F²)`, where `d_F²` is the squared Fréchet distance between the z-scored feature distributions (z-scored with the reference set's statistics). A difference of 1 between two v1 values is a factor of about e (2.7) in the squared distance. With `use_paper_log`, the value is `log(d_F)` as written in the paper's Eq. 3, exactly half the default.
- **v0 values are raw distances** on a completely different scale.
- **No universal threshold.** Values depend on modality, image size, settings, masks and set sizes. The FRD authors stress that absolute values are only meaningful relative to other values computed against the same reference set. Always compare to a baseline.

## Comparability rules

Two FRD values can be compared only if all of these match:

1. FRD version and log convention
2. The reference set, and its role (in v1 the reference is the first input and defines the normalisation)
3. Masks or no masks
4. Feature settings: `exclude_features`, `resize_size`
5. Image preparation: bit depth, intensity windowing or normalisation, voxel spacing, and file format (see "Intensity scale" below)
6. Folders vs saved statistics files. With saved statistics each set is normalised with its own statistics, so the value mainly reflects covariance differences and largely misses shifts in feature means (such as overall brightness). It is less sensitive and not comparable with values computed from folders.

Use the same set sizes for everything you compare (or `match_sample_count`). FRD rises as sets get smaller, so a baseline from two halves is higher than one from two full-size sets; the computing guide for the FRD value has a recipe for baselines of the same size. The FRD paper found FRD stable down to about 10 images per set, where FID-type metrics were not; still, more images give tighter estimates.

## Intensity scale

FRD responds to how the images were exported, not only to what they show. The published FRD includes image diagnostics (each image's raw mean, minimum and maximum), and rescaling also changes how intensities are binned.

- **What a test showed.** With frd-score 1.0.1, halving the brightness of 40 test images (nothing else changed) gave an FRD against the originals of about 6.8. A synthetic set that differed in texture gave about 5.4 against the same originals. So an export difference can outweigh a real one. This was one small test on 2D images; treat the numbers as an illustration.
- **How to recognise it.** The top changed features are the diagnostics for the image's mean, minimum and maximum, each near 2 standard deviations, and the diagnostics class carries a large share of the change (about a quarter in the test, against about 2% for the texture difference).
- **Image size counts too.** The diagnostics also include the number of voxels in the image or mask. If those top the list, the sets differ in image or mask size; use one `resize_size` for both.
- **What to do.** Prepare both sets the same way before comparing: the same bit depth, the same windowing or normalisation, the same conversion from DICOM. If the sets come from different pipelines, say so, and say that part of the FRD may reflect the export.
- **In the interpretation.** When the diagnostics carry more than about a tenth of the change, also give the shares and the top features with the diagnostics left out, so the user sees what else differs.
- **When it is the point.** For out-of-domain and drift checks, an intensity-scale change is a real shift that a downstream model may also react to. Report it as such.

## Turning a score into an answer

- **Ranking models or checkpoints:** same reference, same settings; lowest FRD is closest. If the differences are small compared with the real-vs-real baseline, say the models are hard to tell apart by FRD.
- **Is the synthetic data close to real?** Compare synthetic-vs-real with real-vs-real at the same set sizes (repeated random halves). Near the baseline means inside the range of the baseline's rounds: similar feature distributions. Well above means higher than the baseline in nearly every round: they differ, and the per-feature effect sizes show how.
- **Two sites or scanners:** neither is the natural reference. Name the one you used, give the value between the sites next to each site's own baseline of halves, and add nFRD for a size between 0 and 1.
- **Domain shift and harmonisation:** source-vs-target before and after; a drop means the images moved toward the target domain in radiomic feature space.
- **Check the images actually used.** frd-score skips images whose mask has one voxel or fewer and, in v1, images whose features came out NaN. Report the numbers actually used, and mention skipped files.

## Reading the interpretation

Compute it with every `frd_compute` and `frd_compare_pairs` (`computing.md`); turning on `interpret` adds frd-score's plots.

- **Top changed features:** the features whose distributions differ most, ranked by effect size = (comparison mean − reference mean) ÷ the feature's SD over all images of both sets taken together (one joined table). This is not the usual within-set pooled SD.
  - The sign says which set is higher.
  - An absolute effect size around 0.2 is small, around 1 is large, and near 2 means the sets barely overlap on that feature.
  - The ranking uses the SD over both sets together because shifts measured in reference-set SDs blow up for features that are nearly constant in the reference. frd-score's own plot of sorted feature differences uses reference-set SDs, so its order can differ.
- **Features for half of the total change:** how many features account for half of the summed absolute effect sizes. Few means a specific difference; many means a broad one. (The FRD paper reports 37 of about 500 for one MRI→CT translation model, measured on its own scale.)
- **Share by feature class:** where the difference lives.
  - firstorder = intensity;
  - glcm, glrlm, glszm, ngtdm = texture;
  - diagnostics = image-level numeric descriptors that the published FRD includes. A large diagnostics share points to an intensity-scale difference (see above).
- **Share by filter:** original (unfiltered), wavelet (frequency bands), log (Laplacian of Gaussian, 3D only in frd-score 1.0.1), diagnostics.
- **Plots** (in the run folder; open them to show the user):
  - the t-SNE plot: overlapping clouds mean similar sets, separate clusters a systematic difference;
  - the sorted feature differences plot (log scale): a steep drop means a few dominant features.

Feature names follow PyRadiomics: `<class>_<feature>` for the unfiltered image, and `<filter>_<class>_<feature>` for filtered images, for example `firstorder_Mean`, `glcm_Idmn`, `wavelet-LL_glcm_Correlation`. Wavelet `LL` captures coarse structure; `H` components capture fine detail and edges along each direction.

Translate into plain language, for example "the synthetic images have about 2 SD lower texture correlation and higher entropy: noisier, less structured texture than the real images". Keep the caveat that radiomic differences describe image statistics, not clinical validity.

## Out-of-domain results (`frd_detect_ood`)

- **Image mode:** the score is each test image's L2 distance to the reference mean in normalised radiomic space. The threshold is the reference scores' 95th percentile: mean + 1.645 SD (`gaussian`, the default), the empirical 95th percentile (`counting`, the paper's Eq. 5), or a t-based variant. About 5% of genuinely in-domain images exceed it by chance, so compare the fraction flagged with 0.05, look at the most out-of-domain images, and open the CSV for every score. With small reference sets (under about 50 images) the threshold is slightly strict; with 50+ prefer `use_val_set`.
- Lead with the default rule. If a second rule flags another number, give both.
- **Dataset mode:** nFRD = 2·|AUC − 0.5| for separating reference from test images by their scores. 0 = indistinguishable, 1 = fully separable.

## Nearest-reference results (`frd_nearest_reference`)

Each test image is assigned to the reference set whose mean feature vector is nearest, with features z-scored using the images of all the reference sets taken together. The margin is the gap between the nearest and second-nearest distance: small margins are uncertain assignments. With known labels, compute accuracy or AUC from the CSV. It is a transparent baseline, not a validated classifier.

## Paired-change results (`frd_compare_pairs`)

- **Most and least changed pairs:** pairs ranked by the root-mean-square change of the output's features from its input's, in units of each feature's SD over both folders together. Look at the extremes: in the FRD paper, the most-changed images showed distinct anatomical differences, and the least-changed differed mainly in texture and intensity.
- **Per-feature effect sizes:** as above, with the source images as the reference set.

## Reporting template

> FRD (v1, log(d_F²), frd-score <version>) between <reference> (n = <used>) and <comparison> (n = <used>): <value>. Real-vs-real baseline: <value>. <Masks / non-default settings>. Largest differences: <features in plain language>.

Cite: Konz N., Osuala R., et al. *Fréchet Radiomic Distance (FRD): A Versatile Metric for Comparing Medical Imaging Datasets.* Medical Image Analysis 110 (2026) 103943.
