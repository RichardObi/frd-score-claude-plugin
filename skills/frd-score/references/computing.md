# Computing FRD

These files say how to carry out the procedures of the skill (`frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`) with the open-source frd-score Python package. They are written for frd-score 1.0.1. For each procedure, write a short Python script, run it, and keep the script with the results.

Read this file first. Then read the file for the procedure you need:

| Procedure | File |
|---|---|
| `frd_compute` | `computing-frd-value.md` |
| `frd_save_stats`, and comparing two saved statistics files | `computing-statistics-files.md` |
| Per-image features, which the next three procedures need | `computing-per-image.md` |
| `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs` | `computing-ood-and-pairs.md` |

The published FRD value must always come from frd-score itself (`computing-frd-value.md`). Never compute the distance with code of your own.

## Where to run

Run frd-score where the images are.

- **On the user's computer** (for example in Claude Code): the images stay there. Prefer this for patient data.
- **In a cloud code sandbox:** the images must first be uploaded to the conversation. Before asking for that, tell the user that this sends the images to the conversation, and for patient data recommend running on their own computer.

## Requirement

The frd-score package (version 1.0.1 tested) and pyradiomics must already be present in the Python you run. A plotting library and scikit-learn are needed only for plots and for dataset-level OOD. The skill's main file says what to do when they are not: tell the user and stop.

- **Check first** that frd-score and pyradiomics can both be used from Python. `computing-frd-value.md` says how to find the names of the functions. Note the versions of frd-score, pyradiomics, scikit-learn and Python for the report.
- **If only the plotting library or scikit-learn is missing:** run without plots or without nFRD, and say what is missing.
- **A cloud code sandbox** usually does not have frd-score. Say so before any images are uploaded.

## How frd-score reads images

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

## Long runs

- **How long it takes.** Computing features takes roughly 0.2 to 1 second per 2D image and several seconds per 3D volume. frd-score works on several images at the same time, so a whole folder goes faster than that. Time eight images first and estimate the whole run from that.
- **If a run will take more than a few minutes:**
  - Have the script write what it has finished so far, and its result, to files in the run folder, so that nothing is lost if you stop waiting for it.
  - Tell the user what is running and roughly how long it will take.
- **Load.** By default frd-score uses nearly all of the computer's capacity. Run one large job at a time.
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
- **Feature CSV files.** The option that saves per-image features writes them next to the user's data, and its normalised CSV can list names of other images.
- **Masks.** A mask folder with more files than images gives only a warning, and masks are then paired by position.
- **2D images.** The Laplacian-of-Gaussian filter in the v1 settings is skipped for 2D images, so 2D FRD uses the original image and its wavelet bands.

Each has a workaround in these files, except the 2D one, which needs none. If the frd-score version is newer than 1.0.1, the issues may be fixed. Each workaround is safe to keep. If one does not work on a newer version, say so, and always report the version that ran.
