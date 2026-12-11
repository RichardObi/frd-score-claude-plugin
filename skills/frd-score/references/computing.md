# Computing FRD

This file says how to carry out the procedures named in `SKILL.md` and `applications.md` (`frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`) with the open-source frd-score Python package. It is written for frd-score 1.0.1. For each step, write a short Python script, run it in your shell or code sandbox, and save the results.

## Where to run

Run frd-score where the images are.

- **On the user's computer** (Claude Code, or Claude with a shell on the user's computer): images never leave it. Prefer this for patient data.
- **In a cloud code sandbox:** the user must upload the images to the conversation first. Before asking for an upload, tell the user that this sends the images to the chat, and for identifiable patient data suggest running on their own computer instead.

## Environment

- **What is needed:** Python 3.10 or newer, the frd-score package (version 1.0.1 tested), and pyradiomics. matplotlib and scikit-learn are needed only for plots and for dataset-level OOD.
- **pyradiomics:** the released pyradiomics package does not build on Python 3.10 or newer. frd-score's own instructions install it from the AIM-Harvard pyradiomics repository on GitHub at commit 8ed5793; do the same.
- **Ask first.** Installing fetches packages and creates an environment, so ask the user before installing anything on their computer, and use a dedicated virtual environment (for example a folder named frd-score-env in their home folder). In a disposable cloud sandbox, install directly.
- **If building pyradiomics fails:** on macOS the Xcode command line tools are needed; on Windows, Visual Studio Build Tools with the C++ workload. A prebuilt pyradiomics from a community package channel avoids compiling.
- **Check:** the `frd_score` package and the `radiomics` module both import. Note the installed versions of frd-score, pyradiomics, scikit-learn and Python for the report.

## What frd-score offers

The functions below are in the `frd` module of the `frd_score` package.

- **`compute_frd(paths, ...)`:** FRD between two image folders (reference first) or two saved statistics files. Useful arguments:
  - `frd_version` ("v1", the default and the published FRD, or "v0");
  - `paths_masks` (a list with one mask folder or None per image folder);
  - `use_paper_log`, `match_sample_count`, `means_only`, `resize_size`, `num_workers`, `exclude_features`, `norm_ref`;
  - `interpret` and `interpret_dir` (plots);
  - `save_features` (CSV files).
- **`save_frd_stats(paths, ...)`:** saves one folder's statistics. `paths` is the image folder and the new statistics file, in that order.
- **Building blocks for per-image work:** `get_feature_extractor`, `process_image_mask_pair`, `compute_features`, `calculate_feature_statistics`, `z_score_normalize`, `detect_ood` and `calculate_frechet_distance`.
- **Avoid its command line for OOD:** in 1.0.1 its OOD CSV can pair file names with the wrong scores (see the issue list below). Use the Python functions instead.

frd-score reads only the top level of each folder: files ending in bmp, jpg, jpeg, png, tif, tiff or nii.gz, in sorted name order. It converts colour to greyscale and 2D images to one-slice volumes. Masks are paired with images by sorted order.

## frd_inspect_inputs (before any computation)

Check each folder:
- the number of images frd-score will read;
- whether images sit in subfolders instead (frd-score won't see them);
- the formats present;
- 2D or 3D (a NIfTI volume with more than one slice is 3D);
- image sizes on a sample of files;
- colour.

For each image folder with masks:
- the mask folder must have the same number of files;
- the image and mask names must match after sorting.

Report problems as warnings and resolve them before computing. Do this even if the user is in a hurry: a mismatched mask folder gives a wrong FRD without any error.

## frd_compute (reference, comparison)

1. **Seed first.** Seed NumPy's global random generator (seed 0 unless the user says otherwise) right before calling `compute_frd`. frd-score 1.0.1 draws `match_sample_count` subsamples from it.
2. **Call `compute_frd`** with the reference folder first: in v1 the reference set's statistics normalise both sets.
3. **Count the images actually used.**
   - frd-score skips images whose mask has one voxel or fewer, and in v1 it drops images with any NaN feature. It only logs this.
   - To report the images found and the images used, wrap the module's `calculate_feature_statistics` for the duration of the call and keep its third and fourth return values:
     - the normalised feature arrays, one per set, with one row per image used;
     - the feature names.
4. **Compute the interpretation every time,** from those arrays:
   - For each feature: effect size = (mean in the comparison set minus mean in the reference set) divided by the standard deviation of both sets pooled. Skip features with zero or non-finite spread.
   - Report the 20 largest by magnitude, with sign ("comparison is higher or lower").
   - Report how many features carry half of the total absolute effect.
   - Report the share of the total by feature class. The class is the middle part of a name such as wavelet-LL_glcm_Correlation; a two-part name such as glcm_Correlation belongs to the original image; names starting with diagnostics are image diagnostics.
   - Report the share by filter: original, wavelet or log, taken from the first part before any hyphen.
5. **Plots (`interpret`):** frd-score writes them into `interpret_dir`; point that at the run folder.
   - With scikit-learn 1.7 or newer, frd-score 1.0.1's t-SNE call fails: it passes `n_iter`, which scikit-learn renamed `max_iter`.
   - Before calling, replace the module's `TSNE` name with a small wrapper that turns `n_iter` into `max_iter`, or leave the plots out.
6. **`save_features`:** avoid it, or redirect it.
   - In 1.0.1 it writes CSV files into the parent folder of each image folder, next to the user's data, and its normalised CSV can list the wrong file names when images were skipped.
   - If CSVs are wanted, wrap the module's `save_features_to_csv` so that it writes into the run folder, and say that names in the normalised CSV may be shifted when images were skipped.
7. **Report the value with its scale:**
   - v1 gives the log of the squared Fréchet distance by default;
   - `use_paper_log` gives the log of the distance, as in the paper's Eq. 3 (exactly half the default);
   - v0 gives the raw distance.

**Two statistics files instead of folders:**
- In v1, `compute_frd` refuses them unless `norm_ref` is "independent".
- 1.0.1 can fail or not return when a file holds NaN features. So compute it yourself:
  1. Load `mu` and `sigma` from both files.
  2. Keep the features whose mean and covariance diagonal are finite in both files.
  3. Call `calculate_frechet_distance` on that subset.
  4. Take the log (half of it for the paper's convention).
- If the feature counts differ, the files are not comparable; say so.
- Each file was normalised by its own set, so this comparison misses shifts in feature means. Prefer folders whenever both sets are available.

## frd_save_stats (image folder, statistics file)

Call `save_frd_stats` with the folder and the new file name. Never overwrite an existing file. The file can hold NaN entries for features that do not vary within the set.

## Per-image features (for the three procedures below)

1. Build the extractor with `get_feature_extractor` (v1 settings; image dimension 3 for volumes, 2 otherwise).
2. Call `process_image_mask_pair` for each image (with its mask, or none) in a multiprocessing pool, with the same `resize_size` and version everywhere.
   - It returns nothing for an image it skips, and otherwise the feature vector and a dictionary of named features.
   - Keep the list of files that produced features, in order: the names must stay aligned with the rows.
3. Drop images with any NaN feature, and drop their names with them.

## frd_detect_ood (reference, test)

This follows the FRD paper (Eq. 4 and 5).

1. Compute per-image features for the reference and test sets, as above. If masks are given, check the counts first.
2. Normalise both sets with the reference set:
   - call `z_score_normalize` on each set as 32-bit floats, with the range 0 to 1, the feature names, the reference set as `base_distribution`, and both `replace_nan` and `handle_std_zero` turned off;
   - then drop feature columns that are not finite in either set.
3. Call `detect_ood` with the two normalised arrays, detection type "image", the validation fraction (0.1), `use_val_set`, the threshold rule, the run folder as output folder, the seed, and the file names of the test images actually used.
   - It returns scores, p-values, predictions and the threshold, and writes `ood_predictions.csv`.
   - Call it again with detection type "dataset" for nFRD.
4. Threshold rules (`id_dist_assumption`):
   - "gaussian" (frd-score's default): the mean plus 1.645 standard deviations of the reference images' scores;
   - "counting": the empirical 95th percentile, the paper's Eq. 5;
   - "t";
   - `use_val_set` holds out reference images to set the threshold, which is better with 50 or more reference images.
5. Report:
   - the threshold and its rule;
   - the number and fraction of test images flagged;
   - nFRD;
   - the 50th, 95th and 99th percentiles of the reference images' own distances to the reference mean;
   - the 10 most and 10 least out-of-domain images, with scores;
   - images found and used per set.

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
  - run the script in the background, writing progress lines to a log file;
  - check the log until the result file appears;
  - tell the user what is running and roughly how long it will take.
- **Cores:** frd-score uses all CPU cores but two by default (`num_workers` to change that). Run one large job at a time.
- **macOS and Windows:** a script that uses multiprocessing must keep its work under the main-module guard.

## Outputs

- Write every run into its own new folder, named by date, time and procedure, inside a folder named frd_outputs in the working folder (or a folder the user chooses).
- Save the results there as JSON, with the settings, the seed and the package versions.
- Never write into the user's image folders, and never overwrite earlier results.

## Known frd-score 1.0.1 issues, in short

- **Plots:** t-SNE plots fail with scikit-learn 1.7 or newer (`n_iter` was renamed).
- **Statistics files:** comparing two of them can fail or hang on NaN features.
- **OOD file names:** the command-line OOD CSV shifts file names against scores when images are skipped, dropped or subsampled.
- **Random subsampling:** `match_sample_count` uses NumPy's global random state, unseeded.
- **Feature CSVs:** `save_features` writes them next to the user's data, and its normalised CSV can list shifted names.
- **Masks:** a mask folder with more files than images only logs a warning, and masks are then paired by position.

Each has a workaround above. A later frd-score release may fix these; if the installed version is newer than 1.0.1, check its changelog before applying a workaround.
