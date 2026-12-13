# Computing FRD

This file says how to carry out the procedures named in the skill (`frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`) with the open-source frd-score Python package. It is written for frd-score 1.0.1. For each procedure, write a short Python script, run it, and keep the script with the results.

The published FRD value must always come from frd-score's own `compute_frd`. Never reimplement the distance.

## Where to run

Run frd-score where the images are.

- **On the user's computer** (for example in Claude Code): images never leave it. Prefer this for patient data.
- **In a cloud code sandbox:** the images must first be uploaded to the conversation. Before asking for that, tell the user that this sends the images to the chat, and for identifiable patient data suggest running on their own computer instead.

## Requirement

The frd-score package (version 1.0.1 tested) and pyradiomics must already be present in the Python you run. A plotting library and scikit-learn are needed only for plots and for dataset-level OOD. The skill's main file says what to do when they are not: tell the user and stop.

- **Check first** that the `frd_score` package and the `radiomics` module can both be loaded. Note the versions of frd-score, pyradiomics, scikit-learn and Python for the report.
- **If only the plotting library or scikit-learn is missing:** run without plots or without nFRD, and say what was left out.
- **A cloud code sandbox** usually does not have frd-score. Say so before any images are uploaded.

## What frd-score offers

The functions below are in the `frd` module of the `frd_score` package.

Check the signatures of the functions you call: this file names some arguments by position or by purpose only.

- **`compute_frd`:** FRD between two image folders or two saved statistics files. Its first argument is a list of the two folders (or the two files), reference first. Useful keyword arguments:
  - `frd_version` ("v1", the default and the published FRD, or "v0");
  - `paths_masks` (a list with one mask folder or None per image folder);
  - `use_paper_log`, `match_sample_count`, `means_only`, `resize_size`, `num_workers`, `exclude_features`;
  - `interpret`, and a companion argument for the plots folder;
  - `save_features` (CSV files).
- **`save_frd_stats`:** saves one folder's statistics. Its first argument is a list: the image folder, then the new statistics file.
- **Building blocks for per-image work:** `get_feature_extractor`, `process_image_mask_pair`, `calculate_feature_statistics`, `z_score_normalize`, `detect_ood` and `calculate_frechet_distance`.
- **For OOD, use these functions, not frd-score's own folder-level OOD routine:** in 1.0.1 that routine's CSV can pair file names with the wrong scores (see the issue list at the end).

How frd-score reads and prepares images:

- It reads only the top level of each folder: files ending in bmp, jpg, jpeg, png, tif, tiff or nii.gz, in sorted name order.
- It converts colour to greyscale, and treats each 2D image as a one-slice volume.
- Its v1 settings normalise each image's intensities and resample it to a pixel spacing of 2, using the spacing stored in the file. Images without spacing information, such as PNG, count as spacing 1, so a 64-pixel-wide PNG is analysed at 32 pixels.
- Masks are paired with images by sorted order, not by name.

## frd_inspect_inputs (before any computation)

Check each folder:
- the number of images frd-score will read;
- whether images sit in subfolders instead (frd-score won't see them);
- the formats present (one format per folder);
- 2D or 3D (a NIfTI volume with more than one slice is 3D);
- image sizes, on a sample of files;
- colour;
- bit depth, and the range and mean of the raw intensities, on a sample of files;
- for NIfTI, the voxel spacing.

Compare the folders that will be compared with each other:
- Intensity range or mean that differs a lot between them usually means different export settings (bit depth, windowing, normalisation), not a real difference. See "Intensity scale" in `interpreting-frd.md`.
- Voxel spacing should be correct and comparable.
- Very different set sizes call for `match_sample_count`.

For each image folder with masks:
- the mask folder must have the same number of files;
- the image and mask names must match after sorting.

Report problems as warnings and resolve them before computing. Do this even if the user is in a hurry: a mismatched mask folder gives a wrong FRD without any error.

## frd_compute (reference, comparison)

1. **Seed first.** frd-score 1.0.1 draws `match_sample_count` subsamples from its array library's module-level random state. Seed that state (seed 0 unless the user says otherwise) right before calling `compute_frd`.
2. **Call `compute_frd`** with the reference folder first: in v1 the reference set's statistics normalise both sets.
3. **Count the images actually used.**
   - frd-score skips images whose mask has one voxel or fewer, and in v1 it drops images with any NaN feature. It only logs this.
   - To get the numbers, replace the module's `calculate_feature_statistics` with a wrapper for the duration of the call, and restore the original afterwards, even if the call fails. The wrapper calls the original and keeps the third and fourth items of its result:
     - the normalised feature arrays, one per set, with one row per image used;
     - the feature names.
   - Report images found (files in the folder) and images used (rows) for each set.
4. **Compute the interpretation every time,** from those arrays:
   - For each feature: effect size = (mean in the comparison set minus mean in the reference set) divided by the standard deviation of both sets pooled. Skip features with zero or non-finite spread.
   - Report the 20 largest by magnitude, with sign ("comparison is higher or lower").
   - Report how many features carry half of the total absolute effect.
   - Report the share of the total by feature class. The class is the middle part of a name such as wavelet-LL_glcm_Correlation; a two-part name such as glcm_Correlation belongs to the original image; names starting with diagnostics are image diagnostics.
   - Report the share by filter: original, wavelet or log, taken from the first part before any hyphen.
5. **Plots (`interpret`):** frd-score writes them into its plots folder; set that argument to the run folder.
   - With scikit-learn 1.7 or newer, frd-score 1.0.1's t-SNE call fails: it passes the iteration-count argument under its old name, which scikit-learn has renamed.
   - Before calling, wrap the t-SNE class that the module uses so that the old argument is passed on under the new name, or leave the plots out.
6. **`save_features`:** avoid it, or send its files to the run folder.
   - In 1.0.1 it writes CSV files into the parent folder of each image folder, next to the user's data, and its normalised CSV can list the wrong file names when images were skipped.
   - If CSVs are wanted, wrap the module's `save_features_to_csv` so that it writes into the run folder, and say that names in the normalised CSV may be shifted when images were skipped.
7. **Report the value with its scale:**
   - v1 gives the log of the squared Fréchet distance by default;
   - `use_paper_log` gives the log of the distance, as in the paper's Eq. 3 (exactly half the default);
   - v0 gives the raw distance.

**Two statistics files instead of folders:**
- In v1, `compute_frd` refuses them with its default settings, and 1.0.1 can fail or never finish when a file holds NaN features. So compute it yourself:
  1. Read `mu` and `sigma` from both files.
  2. Keep the features whose mean and covariance diagonal are finite in both files.
  3. Call `calculate_frechet_distance` on that subset (both means, both covariances).
  4. Take the log (half of it for the paper's convention).
- If the feature counts differ, the files are not comparable; say so.
- Each file was normalised by its own set, so this comparison misses shifts in feature means. Prefer folders whenever both sets are available.

## frd_save_stats (image folder, statistics file)

Call `save_frd_stats` with the folder and the new file name. Never overwrite an existing file. The file can hold NaN entries for features that do not vary within the set.

## Per-image features (for the three procedures below)

These procedures use FRD v1.

1. **Create the extractor once** with `get_feature_extractor`: `frd_version` "v1", and `image_dim` 3 for volumes or 2 otherwise.
2. **Extract per image** with `process_image_mask_pair`, in parallel worker processes.
   - Its first argument is one pair: the image file and the mask file, or None for no mask.
   - Pass the extractor as `feature_extractor`, and the same `resize_size` and `frd_version` for every image.
   - It returns None for an image it skips. Otherwise it returns three things: the list of feature values, a dictionary from feature name to value, and the feature count.
3. **Keep names aligned with rows.** Keep the files that produced features, in order, next to their feature rows. Then drop images with any NaN feature, and drop their names with them.
4. **Check:** the number of rows equals the number of names, and every image has the same number of features.

## frd_detect_ood (reference, test)

This follows the FRD paper (Eq. 4 and 5).

1. Compute per-image features for the reference and test sets, as above. If masks are given, check the counts first.
2. Normalise both sets with the reference set:
   - call `z_score_normalize` on each set as 32-bit floats, with `feature_names`, the reference set as `base_distribution`, and both `replace_nan` and `handle_std_zero` turned off;
   - then drop feature columns that are not finite in either set.
3. Call `detect_ood`. Its arguments, in order:
   1. a list of the two normalised arrays, reference first;
   2. the detection type, "image";
   3. the validation fraction (0.1);
   4. whether to hold out reference images for the threshold (`use_val_set`);
   5. the threshold rule;
   6. the output folder (the run folder);
   7. the seed;
   8. the names of the test images actually used.
   It returns a dictionary with `scores`, `p_values`, `predictions` and `threshold`, and writes a predictions CSV into the output folder.
4. Call `detect_ood` again with the detection type "dataset"; the result's `nfrd` is the dataset-level score.
5. Threshold rules:
   - "gaussian" (frd-score's default): the mean plus 1.645 standard deviations of the reference images' scores;
   - "counting": the empirical 95th percentile, the paper's Eq. 5;
   - "t";
   - `use_val_set` holds out reference images to set the threshold, which is better with 50 or more reference images.
6. Report:
   - the threshold and its rule;
   - the number and fraction of test images flagged;
   - nFRD;
   - the 50th, 95th and 99th percentiles of the reference images' own distances to the reference mean;
   - the 10 most and 10 least out-of-domain images, with scores;
   - images found and used per set.
7. **Check:** the CSV has one row per test image used, and with the "counting" rule about 5% of the reference images' own distances lie above the threshold.

## frd_nearest_reference (labelled references, test)

This follows the FRD paper (Eq. 6).

1. Compute per-image features for every labelled reference set and for the test set.
2. Z-score all of them with the mean and standard deviation of all reference images pooled. Drop features with zero or non-finite spread.
3. For each test image, compute the distance to each reference set's mean and assign the nearest. The margin is the second-nearest distance minus the nearest.
4. Write a CSV with the file name, the assigned label, every distance and the margin.
5. Report the counts per label and the least certain images (the smallest margins).

## frd_compare_pairs (source, output)

1. Pair files whose names match without the extension (count nii.gz as one extension).
2. Compute per-image features for both folders, and keep the pairs where both images produced features.
3. Scale every feature by the standard deviation of both sets pooled. For each pair, compute the root-mean-square change across features.
4. Write a CSV sorted by change.
5. Report:
   - the median change;
   - the most and least changed pairs;
   - names without a partner;
   - per-feature effect sizes as in `frd_compute`.

## Long runs

- **Speed:** feature extraction takes roughly 0.2 to 1 second per 2D image and several seconds per 3D volume, per CPU core. Time eight images first and extrapolate.
- **If a run will take more than a few minutes:**
  - have the script save its progress and its result to files in the run folder, so nothing is lost if you stop waiting for it;
  - tell the user what is running and roughly how long it will take.
- **Cores:** frd-score uses all CPU cores but two by default (`num_workers` to change that). Run one large job at a time.
- **Parallel work:** keep the script's work under the main-module guard, which some operating systems require.

## Outputs

- Write every run into its own new folder, named by date, time and procedure, inside a folder named frd_outputs in the working folder (or a folder the user chooses).
- Save there:
  - the results as JSON, with the settings, the seed and the package versions;
  - the script you ran, so the user can repeat or audit the run.
- Never write into the user's image folders, and never overwrite earlier results.

## Checks before reporting

- **Same settings everywhere:** every value you compare was computed with the same version, masks, `resize_size` and seed.
- **Counts add up:** images found, skipped and used, for each set.
- **Baseline makes sense:** the real-vs-real or other baseline value is clearly lower than the values you call "different". A folder compared with an exact copy of itself gives minus infinity in v1 (zero distance, then the log); that is expected.
- **Rerun gives the same value:** with the same seed, the value repeats exactly.

## Known frd-score 1.0.1 issues, in short

- **Plots:** t-SNE plots fail with scikit-learn 1.7 or newer (an argument was renamed).
- **Statistics files:** comparing two of them can fail or hang on NaN features.
- **OOD file names:** the CSV from frd-score's own folder-level OOD routine shifts file names against scores when images are skipped, dropped or subsampled.
- **Random subsampling:** `match_sample_count` uses the array library's module-level random state, unseeded.
- **Feature CSVs:** `save_features` writes them next to the user's data, and its normalised CSV can list shifted names.
- **Masks:** a mask folder with more files than images only logs a warning, and masks are then paired by position.
- **2D images:** the Laplacian-of-Gaussian filter in the v1 settings is skipped for 2D images, so 2D FRD uses the original image and its wavelet bands.

Each has a workaround above, except the 2D one, which needs none. If the frd-score version is newer than 1.0.1, the issues may be fixed. The workarounds are safe to keep; if one fails on a newer version, say so, and always report the version that ran.
