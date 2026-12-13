# Computing FRD

This file says how to carry out the procedures of the skill (`frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`) with the open-source frd-score Python package. It is written for frd-score 1.0.1. For each procedure, write a short Python script, run it, and keep the script with the results.

The published FRD value must always come from frd-score's own `compute_frd`. Never compute the distance with code of your own.

## Where to run

Run frd-score where the images are.

- **On the user's computer** (for example in Claude Code): the images stay there. Prefer this for patient data.
- **In a cloud code sandbox:** the images must first be uploaded to the conversation. Before asking for that, tell the user that this sends the images to the conversation, and for patient data recommend running on their own computer.

## Requirement

The frd-score package (version 1.0.1 tested) and pyradiomics must already be present in the Python you run. A plotting library and scikit-learn are needed only for plots and for dataset-level OOD. The skill's main file says what to do when they are not: tell the user and stop.

- **Check first** that the `frd_score` package and the `radiomics` package can both be used. Note the versions of frd-score, pyradiomics, scikit-learn and Python for the report.
- **If only the plotting library or scikit-learn is missing:** run without plots or without nFRD, and say what is missing.
- **A cloud code sandbox** usually does not have frd-score. Say so before any images are uploaded.

## What frd-score provides

The functions below are in the `frd` part of the `frd_score` package. Check the signatures of the functions you use: this file names some arguments by position or by purpose only.

- **Computing FRD.** `compute_frd` gives the FRD between two image folders or two saved statistics files. Its first argument is a list of the two folders (or the two files), reference first. Other arguments:
  - `frd_version`. The default, v1, is the published FRD. The other value is v0.
  - `paths_masks`. A list with one mask folder, or None, for each image folder.
  - `use_paper_log`, `match_sample_count`, `means_only`, `resize_size` and `exclude_features`, as described in the skill.
  - `interpret`, with a companion argument for the plots folder.
  - `save_features`, for CSV files.
- **Saving statistics.** `save_frd_stats` saves the statistics of one folder. Its first argument is a list: the image folder, then the new statistics file.
- **Per-image work.** Use `get_feature_extractor`, `process_image_mask_pair`, `calculate_feature_statistics`, `z_score_normalize`, `detect_ood` and `calculate_frechet_distance`.
- **For OOD, use these functions, not frd-score's own folder-level OOD routine.** In 1.0.1 the CSV from that routine can pair file names with scores of other images (see the issue list at the end).

How frd-score reads images:

- It reads only the top level of each folder, in sorted name order: PNG, JPG, TIFF and BMP files (JPG and TIFF in both of their usual spellings) and `.nii.gz` volumes.
- It converts colour to greyscale, and reads each 2D image as a volume that is one image thick.
- Its v1 settings rescale the intensities of each image, and then change its resolution to a pixel spacing of 2, using the spacing in the file. An image with no spacing in the file, such as a PNG, has spacing 1, so a PNG is reduced to half its width and height.
- Masks are paired with images by sorted order, not by name.

## frd_inspect_inputs (before computing anything)

Check each folder for:
- The number of images frd-score will read.
- Images in subfolders, which frd-score will not see.
- The formats present. Each folder needs one format.
- 2D or 3D. A NIfTI volume that is more than one image thick is 3D.
- Image sizes, on a sample of files.
- Colour.
- Bit depth, and the range and mean of the raw intensities, on a sample of files.
- For NIfTI, the voxel spacing.

Compare the folders that will be compared with each other:
- Intensity range or mean that differs strongly between them usually means different export settings (bit depth, windowing, normalisation), not a real difference. See "Intensity scale" in `interpreting-frd.md`.
- Voxel spacing should be correct and similar.
- Very different set sizes are a reason to use `match_sample_count`.

For each image folder with masks:
- The mask folder must have the same number of files.
- The image and mask names must match after they are sorted.

Report what you find as warnings, and fix each one before computing. Do this even when the user wants a quick answer: a mask folder that does not match gives an FRD that is not valid, without any warning.

## frd_compute (reference, comparison)

1. **Seed first.** For `match_sample_count`, frd-score 1.0.1 selects images with the shared number generator of its array library, and sets no seed. Seed that generator (seed 0 unless the user says otherwise) right before you run `compute_frd`.
2. **Run `compute_frd` with the reference folder first.** In v1 both sets are normalised with the statistics of the reference set.
3. **Find how many images were actually used.**
   - frd-score skips images whose mask has one voxel or fewer, and in v1 it removes images with any NaN feature. It reports this only in its log output.
   - To get the numbers, use your own version of frd-score's `calculate_feature_statistics` while `compute_frd` runs, and set the original back when it stops, whether it stops normally or not. Your version runs the original, takes a copy of items three and four of the four items that the original gives back, and gives everything back unchanged.
   - Of those two items, the first contains the normalised features: one table for each set, with one line for each image used. The second contains the feature names.
   - Report the images found (files in the folder) and the images used (lines in the table) for each set.
4. **Compute the interpretation every time, from those tables.**
   - For each feature: effect size = (mean in the comparison set minus mean in the reference set) ÷ the SD of both sets pooled. Skip features whose pooled SD is zero or not a valid number.
   - Report the twenty with the largest absolute effect size, and say for each whether the comparison set is higher or lower.
   - Report how many features carry half of the total absolute effect.
   - Report the share of the total by feature class. In a name with three parts, such as wavelet-LL_glcm_Correlation, the class is the second part. A name with two parts is a feature of the original image, and its class is the first part. Names that start with diagnostics are image diagnostics.
   - Report the share by filter. A name with three parts starts with its filter, wavelet or log, and then band or scale details. A name with two parts is original.
5. **Plots (`interpret`).** frd-score writes them into its plots folder. Set that argument to the run folder.
   - With scikit-learn 1.7 or newer, the t-SNE step of frd-score 1.0.1 stops with an exception. It gives the t-SNE class its number of iterations under an old argument name, which scikit-learn has since changed.
   - Before you run `compute_frd`, use your own version of the t-SNE class that frd-score uses. Your version gives the old argument to the real class under its new name. Or run without plots.
6. **`save_features`.** Avoid it, or send its files to the run folder.
   - In 1.0.1 it writes CSV files into the folder above each image folder, next to the user's data, and its normalised CSV can list file names of other images when images were skipped.
   - If CSV files are needed, use your own version of frd-score's `save_features_to_csv`, so that the files go into the run folder. Say that names in the normalised CSV may not match their lines when images were skipped.
7. **Report the value with its scale.**
   - v1 gives the log of the squared Fréchet distance by default.
   - `use_paper_log` gives the log of the distance, as in the paper's Eq. 3. That is exactly half the default.
   - v0 gives the raw distance.

**Two statistics files in place of folders:**
- In v1, `compute_frd` does not accept them with its default settings, and 1.0.1 can stop with an exception or never finish when a file contains NaN features. So compute it yourself:
  1. Read the two items in each file: the vector of feature means and the covariance matrix.
  2. Keep the features whose mean and whose own variance are valid numbers in both files.
  3. Run `calculate_frechet_distance` on those features. Its arguments are the means and covariance of the first file, then those of the second.
  4. Take the log. For the paper's convention, take half of it.
- If the two files have different numbers of features, they cannot be compared. Say so.
- Each file was normalised by its own set, so this comparison misses shifts in feature means. Prefer folders whenever both sets are available.

## frd_save_stats (image folder, statistics file)

Run `save_frd_stats` with the folder and the new file name. Never write over a file that is already there. The file can contain NaN values for features that are the same for every image in the set.

## Per-image features (for the three procedures below)

These procedures use FRD v1.

1. **Run `get_feature_extractor` one time.** Give it the version, v1, and the image dimension: 3 for volumes, 2 for other images. Keep what it gives back for step 2.
2. **Compute the features of each image** with `process_image_mask_pair`, on several images in parallel.
   - Its first argument is one pair: the image file and the mask file, or None when there is no mask.
   - Give it the result of step 1, and the same `resize_size` and version for every image.
   - It gives back None for an image it skips. For any other image it gives back three items: the list of feature values, the feature values by name, and the number of features.
3. **Keep names and features together.** Keep the files that gave features, in order, next to their features. Then remove the images with any NaN feature, and remove their names with them.
4. **Check** that there are as many names as lines of features, and that every image has the same number of features.

## frd_detect_ood (reference, test)

This is the out-of-domain score and threshold of the FRD paper.

1. Compute per-image features for the reference and test sets, as above. If masks are given, first check that each mask folder has as many files as its image folder.
2. Apply the normalisation of the reference set to both sets.
   - Run `z_score_normalize` on each set, in single precision. Give it the feature names, and the reference set as the set that defines the normalisation. Turn its two settings for NaN and for zero SD to no.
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
5. Threshold rules:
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
7. **Check** that the CSV has one line for each test image used. With the `counting` rule, about 5% of the reference images' own distances are above the threshold.

## frd_nearest_reference (labelled references, test)

This is the nearest-reference rule of the FRD paper (Eq. 6).

1. Compute per-image features for every labelled reference set and for the test set.
2. Standardise all of them with the mean and SD of all reference images pooled. Remove features whose SD is zero or not a valid number.
3. For each test image, compute the distance to the mean of each reference set, and assign the nearest. The margin is the distance to the second-nearest minus the distance to the nearest.
4. Write a CSV with the file name, the assigned set, every distance and the margin.
5. Report how many images were assigned to each set, and the images with the lowest margins, which are the least sure.

## frd_compare_pairs (source, output)

1. Pair files that have the same name apart from the file type. Treat `.nii.gz` as one file type.
2. Compute per-image features for both folders, and keep the pairs where both images gave features.
3. Scale every feature by the SD of both sets pooled. For each pair, compute the root-mean-square change across features.
4. Write a CSV sorted by change.
5. Report:
   - The mean change.
   - The most and the least changed pairs.
   - Names that have no match in the other folder.
   - Per-feature effect sizes as in `frd_compute`.

## Long runs

- **How long it takes.** Computing features takes roughly 0.2 to 1 second per 2D image and several seconds per 3D volume, for each processor in use. Time eight images first and estimate the whole run from that.
- **If a run will take more than a few minutes:**
  - Have the script write what it has finished so far, and its result, to files in the run folder, so that nothing is lost if you stop waiting for it.
  - Tell the user what is running and roughly how long it will take.
- **Load.** By default frd-score uses all but two of the computer's processors. Run one large job at a time.
- **Parallel work.** Put the work of the script inside its main block, which some operating systems need for parallel work.

## Outputs

- Write every run into its own new folder, with the date, the time and the procedure in its name, inside a folder with the name frd_outputs in the working folder (or a folder the user selects).
- Save there:
  - The results as JSON, with the settings, the seed and the package versions.
  - The script you ran, so the user can run it a second time or audit it.
- Never write into the user's image folders, and never write over earlier results.

## Checks before reporting

- **Same settings everywhere.** Every value you compare was computed with the same version, masks, `resize_size` and seed.
- **The numbers add up.** Images found, skipped and used, for each set.
- **The baseline is lower.** The real-vs-real or other baseline value is clearly lower than the values you describe as different. A folder compared with an exact copy of itself gives no valid number in v1 (the distance is zero, and zero has no log), which is correct.
- **A second run gives the same value.** With the same seed, the value is exactly the same.

## Known frd-score 1.0.1 issues, in short

- **Plots.** The t-SNE plots do not work with scikit-learn 1.7 or newer, because an argument name changed.
- **Statistics files.** Comparing two of them can stop with an exception or never finish when they hold NaN features.
- **OOD file names.** The CSV from frd-score's own folder-level OOD routine pairs file names with scores of other images when images are skipped or removed, or when `match_sample_count` is used.
- **Selecting images.** `match_sample_count` uses the shared number generator of the array library, with no seed.
- **Feature CSV files.** `save_features` writes them next to the user's data, and its normalised CSV can list names of other images.
- **Masks.** A mask folder with more files than images gives only a warning, and masks are then paired by position.
- **2D images.** The Laplacian-of-Gaussian filter in the v1 settings is skipped for 2D images, so 2D FRD uses the original image and its wavelet bands.

Each has a workaround above, except the 2D one, which needs none. If the frd-score version is newer than 1.0.1, the issues may be fixed. Each workaround is safe to keep. If one does not work on a newer version, say so, and always report the version that ran.
