# Out-of-domain scores, nearest reference and paired changes

Read `computing.md` first, then `computing-per-image.md`. This file is written for frd-score 1.0.1. The functions are in the same part of the package as those in `computing-frd-value.md`.

For OOD, use the functions named here, not frd-score's own folder-level OOD routine. In 1.0.1 the CSV from that routine can pair file names with scores of other images.

## frd_detect_ood (reference, test)

This is the out-of-domain score and threshold of the FRD paper.

1. Compute per-image features for the reference and test sets (`computing-per-image.md`). If masks are given, first check that each mask folder has as many files as its image folder.
2. Apply the normalisation of the reference set to both sets.
   - Change both tables to single precision. Then run `z_score_normalize` on each of them. Give it the feature names, and the reference table as the set that defines the normalisation (its argument for the base distribution). Turn its two settings for NaN and for zero SD to no.
   - Then remove the features that are not valid numbers in either set.
3. Run `detect_ood`. Its arguments, in order:
   1. A list of the two normalised tables, reference first.
   2. The detection type: `image`.
   3. The validation fraction: one tenth.
   4. Whether to set the threshold on reference images that are kept apart (`use_val_set`).
   5. The threshold rule.
   6. The output folder: the run folder.
   7. The seed.
   8. The names of the test images actually used.
   The result contains `scores`, `p_values`, `predictions` and `threshold`, and a CSV of the predictions is written into the output folder.
4. Run `detect_ood` one more time with the detection type `dataset`. The value under `nfrd` in that result is the dataset-level score.
5. Threshold rules. Give the `gaussian` rule as the main result, because it is frd-score's default, if the user has not asked for another. If you also compute a second rule, give the number flagged under each, and name the images on which they differ.
   - `gaussian` is frd-score's default: the mean plus 1.645 SD of the scores of the reference images.
   - `counting` is the empirical 95th percentile, the paper's Eq. 5.
   - `t` uses a t distribution.
   - `use_val_set` sets the threshold on reference images that are kept apart. Use it with 50 or more reference images.
6. Report:
   - The threshold and its rule.
   - The number and the fraction of test images flagged.
   - nFRD.
   - The 95th percentile and the maximum of the reference images' own distances to the reference mean.
   - The 10 most and the 10 least out-of-domain images, with scores.
   - Images found and used for each set.
   - For a list to check by eye: the flagged images in order of score. If the user wants to look at them, write one image into the run folder that shows them side by side with their names and scores.
7. **Check** that the CSV has one line for each test image used. With the `counting` rule, about 5% of the reference images' own distances are above the threshold. Without `use_val_set`, the threshold and nFRD come from the same reference images that define the normalisation, so the threshold is a little low. Say so when the reference set has fewer than about 50 images.

## frd_nearest_reference (labelled references, test)

This is the nearest-reference rule of the FRD paper (Eq. 6).

1. Compute per-image features for every labelled reference set and for the test set.
2. Put the raw features of all reference sets into one table, and standardise every set with the mean and SD of that table. This is your own arithmetic; it needs no routine of frd-score. Remove features whose SD is zero or not a valid number.
3. For each test image, compute the Euclidean distance to the mean of each reference set, and assign the nearest. The margin is the distance to the second-nearest minus the distance to the nearest.
4. Write a CSV with the file name, the assigned set, every distance and the margin.
5. **Check how far the assignments can be trusted.** Take each reference image in turn, compute the mean of its own set without it, and assign it like a test image. Report, for each set, the share of its images that are assigned to it.
6. Report how many test images were assigned to each set, and the images with the lowest margins, which are the least sure. No margin is calibrated: say which margin you used to flag images, and that it is your choice.

## frd_compare_pairs (source, output)

1. Pair files that have the same name apart from the file type. Treat `.nii.gz` as one file type.
2. Compute per-image features for both folders, and keep the pairs where both images gave features. The analysis covers matched pairs only: name the files that have no match first in your answer.
3. Use the raw features. Divide every feature by its SD (the population SD) over the images of both folders taken together (one joined table, as for the effect sizes in `computing-frd-value.md`). For each pair, compute the root-mean-square change across features.
4. Write a CSV sorted by change.
5. **Give the change a scale.** Compute the same measure between each source image and a different source image. If the matched pairs change about as much as that, the processing changed the features as much as two different images differ. In one test with a smoothing filter on lung ultrasound, both medians were about 1.15.
6. Report:
   - The median change, next to the median between different source images.
   - The most and the least changed pairs. Write one image into the run folder that shows them with source and output side by side, and look at it before you describe what changed.
   - Names that have no match in the other folder.
   - Per-feature effect sizes as in `frd_compute`.
