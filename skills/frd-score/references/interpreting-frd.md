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
4. Feature settings: `exclude_features`, `image_types`, `features`, `resize_size`
5. Image preparation: bit depth, intensity windowing or normalisation, voxel spacing, and file format (see "Intensity scale" below)
6. Folder mode vs `.npz` mode. In `.npz` mode each set is normalised with its own statistics, so the value mainly reflects covariance differences and largely misses shifts in feature means (such as overall brightness). It is less sensitive and not comparable with folder-mode values.

Use similar set sizes for everything you compare (or `match_sample_count`). The FRD paper found FRD stable down to about 10 images per set, where FID-type metrics were not; still, more images give tighter estimates.

## Intensity scale

FRD responds to how the images were exported, not only to what they show. The published FRD includes image diagnostics (each image's raw mean, minimum and maximum), and rescaling also changes how intensities are binned.

- **What a test showed.** With frd-score 1.0.1, halving the brightness of 40 test images (nothing else changed) gave an FRD against the originals of about 6.8. A synthetic set that differed in texture gave about 5.4 against the same originals. So an export difference can outweigh a real one. This was one small test on 2D images; treat the numbers as an illustration.
- **How to recognise it.** `frd_inspect_inputs` reports each folder's raw intensity range and mean, and warns when they differ. In the interpretation, the top changed features are `diagnostics_Image-original_Mean`, `Minimum` and `Maximum`, each near 2 SD, and `diagnostics` carries a large share of the change (about 30% in the test, against about 2% for the texture difference).
- **What to do.** Prepare both sets the same way before comparing: the same bit depth, the same windowing or normalisation, the same conversion from DICOM. If the sets come from different pipelines, say so, and say that part of the FRD may reflect the export.
- **When it is the point.** For out-of-domain and drift checks, an intensity-scale change is a real shift that a downstream model may also react to. Report it as such.

## Turning a score into an answer

- **Ranking models or checkpoints:** same reference, same settings; lowest FRD is closest. If the differences are small compared with the real-vs-real baseline, say the models are hard to tell apart by FRD.
- **Is the synthetic data close to real?** Compare synthetic-vs-real with real-vs-real (two disjoint halves). Near the baseline: similar feature distributions. Well above: they differ; `interpret: true` shows how.
- **Domain shift and harmonisation:** source-vs-target before and after; a drop means the images moved toward the target domain in radiomic feature space.
- **Check `images_used`.** frd-score skips images whose mask has one voxel or fewer and, in v1, images whose features came out NaN. Report the numbers actually used, and mention skipped files.

## Reading the interpretation output

The MCP tools return it with `interpret: true`; the Python helper (`python-helpers.md`) always returns it, and `interpret: true` adds frd-score's plots.

- `top_changed_features`: the features whose distributions differ most, ranked by `effect_size` = (comparison mean − reference mean) ÷ the feature's SD over both sets pooled. Its sign says which set is higher (`comparison_is`); |effect_size| around 0.2 is small, around 1 large, and near 2 means the sets barely overlap on that feature. Where the reference set varies, `shift_in_reference_sd` gives the same shift in reference-set SDs. (The ranking uses pooled SDs because shifts in reference SDs blow up for features that are nearly constant in the reference; frd-score's own `sorted_feature_differences.png` plot uses reference-SD units, so its order can differ.)
- `features_for_half_of_total_change`: how many features account for half of the summed |effect_size|. Few means a specific difference; many means a broad one. (The FRD paper reports 37 of about 500 for one MRI→CT translation model, measured on its own scale.)
- `share_of_change_by_feature_class`: where the difference lives (firstorder = intensity; glcm, glrlm, glszm, gldm, ngtdm = texture; diagnostics = image-level numeric descriptors that the published FRD includes).
- `share_of_change_by_filter` (helper): the same split by image filter: `original` (unfiltered), `wavelet` (frequency bands), `log` (Laplacian of Gaussian, 3D only in frd-score 1.0.1), `diagnostics`.
- Plots (saved in the run folder and listed under `plots`; the MCP tools also return them as images): `radiomic_tsne.png` (overlapping clouds = similar sets; separate clusters = systematic difference) and `sorted_feature_differences.png` (log scale; a steep drop = a few dominant features).

Feature names follow PyRadiomics: `<class>_<feature>` for the unfiltered image, and `<filter>_<class>_<feature>` for filtered images, e.g. `firstorder_Mean`, `glcm_Idmn`, `wavelet-LL_glcm_Correlation`. Wavelet `LL` captures coarse structure; `H` components capture fine detail and edges along each direction.

Translate into plain language, e.g. "the synthetic images have about 2 SD lower texture correlation and higher entropy: noisier, less structured texture than the real images". Keep the caveat that radiomic differences describe image statistics, not clinical validity.

## Out-of-domain results (`frd_detect_ood`)

- **Image mode:** `ood_score` is each test image's L2 distance to the reference mean in normalised radiomic space. The threshold is the reference scores' 95th percentile: mean + 1.645 SD (`gaussian`, the default), the empirical 95th percentile (`counting`, the paper's Eq. 5), or a t-based variant. About 5% of genuinely in-domain images exceed it by chance, so compare `fraction_flagged` with 0.05, look at `most_out_of_domain`, and open the CSV for every score. With small reference sets (under about 50 images) the threshold is slightly strict; with 50+ prefer `use_val_set: true`.
- **Dataset mode:** nFRD = 2·|AUC − 0.5| for separating reference from test images by their scores. 0 = indistinguishable, 1 = fully separable.

## Nearest-reference results (`frd_nearest_reference`)

Each test image is assigned to the reference set whose mean feature vector is nearest, with features z-scored using all the reference sets pooled. `margin` is the gap between the nearest and second-nearest distance: small margins are uncertain assignments. With known labels, compute accuracy or AUC from the CSV. It is a transparent baseline, not a validated classifier.

## Paired-change results (`frd_compare_pairs`)

- `most_changed` / `least_changed`: pairs ranked by `rms_feature_change`, the root-mean-square change of the output's features from its input's, in pooled-SD units. Look at the extremes: in the FRD paper, the most-changed images showed distinct anatomical differences, and the least-changed differed mainly in texture and intensity.
- `interpretation`: as above, with the source images as the reference set.

## Reporting template

> FRD (v1, log(d_F²), frd-score <version>) between <reference> (n = <used>) and <comparison> (n = <used>): <value>. Real-vs-real baseline: <value>. <Masks / non-default settings>. Largest differences: <features in plain language>.

Cite: Konz N., Osuala R., et al. *Fréchet Radiomic Distance (FRD): A Versatile Metric for Comparing Medical Imaging Datasets.* Medical Image Analysis 110 (2026) 103943. doi:10.1016/j.media.2026.103943
