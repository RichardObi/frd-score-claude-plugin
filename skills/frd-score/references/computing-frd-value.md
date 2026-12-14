# Computing the FRD value (frd_compute)

Read `computing.md` first. This file is written for frd-score 1.0.1.

## Take the exact names from the installed package

This file gives the functions and arguments of frd-score by what they do. Before the first run, list the functions in the frd part of the installed frd-score package, and read the signature and the first line of the documentation of each one. Use the names you find there.

You need three of them:
- **The main routine.** Its documentation says that it computes the Fréchet Radiomics Distance between two image distributions. Its first argument is a list of the two folders, reference first.
- **The statistics routine.** Its documentation says that it extracts features and computes the statistics (mean and covariance) of each distribution. Its first argument is the lists of files, and it gives back four items. It is not the one that resolves folders and statistics files.
- **The CSV routine.** Its documentation says that it saves extracted feature data to a CSV file.

Arguments of the main routine that this skill uses:
- The version argument. The default, v1, is the published FRD. The other value is v0.
- The masks argument. A list with one mask folder, or None, for each image folder.
- `use_paper_log`, `match_sample_count`, `means_only`, `resize_size` and `exclude_features`, as described in the skill.
- `interpret`, with a companion argument for the plots folder.
- The argument that saves the features as CSV files.

## frd_compute (reference, comparison)

1. **Seed first.** For `match_sample_count`, frd-score 1.0.1 selects images with the shared number generator of its array library, and sets no seed. Seed that generator just before you run the main routine. Use seed 0 if the user gives no other seed.
2. **Run the main routine with the reference folder first.** In v1 both sets are normalised with the statistics of the reference set.
3. **Find how many images were actually used.**
   - frd-score skips images whose mask has one voxel or fewer, and in v1 it removes images with any NaN feature. It reports this only in its log output.
   - To get the numbers, use your own version of the statistics routine while the main routine runs, and set the original back when it ends, whether it ends normally or with an exception. Your version runs the original, takes a copy of items three and four of the four items that the original gives back, and gives everything back unchanged.
   - Of those two items, the first contains the normalised features: one table for each set, with one line for each image used. The second contains the feature names.
   - Report the images found (files in the folder) and the images used (lines in the table) for each set.
4. **Compute the interpretation every time, from those tables.**
   - For each feature: effect size = (mean in the comparison set minus mean in the reference set) ÷ the SD of both sets pooled. Skip features whose pooled SD is zero or not a valid number.
   - Report the twenty with the largest absolute effect size, and say for each whether the comparison set is higher or lower.
   - Report how many features carry half of the total absolute effect.
   - Report the share of the total by feature class. In a name with three parts, such as wavelet-LL_glcm_Correlation, the class is the second part. A name with two parts is a feature of the original image, and its class is the first part. Names whose first part is diagnostics are image diagnostics.
   - Report the share by filter. In a name with three parts, the first part is the filter, wavelet or log, followed by its band or scale. A name with two parts is original.
5. **Plots (`interpret`).** frd-score writes them into its plots folder. Set that argument to the run folder.
   - With scikit-learn 1.7 or newer, the t-SNE step of frd-score 1.0.1 ends with an exception. It gives the t-SNE class its number of rounds under an old argument name, which scikit-learn has since changed.
   - Before you run the main routine, use your own version of the t-SNE class that frd-score uses. Your version gives the old argument to the real class under its new name. Or run without plots.
6. **CSV files of the features.** Do not use the argument that saves them, or have its files written to the run folder.
   - In 1.0.1 it writes CSV files into the folder above each image folder, next to the user's data, and its normalised CSV can list file names of other images when images were skipped.
   - If CSV files are needed, use your own version of the CSV routine, so that the files are written into the run folder. Say that names in the normalised CSV may not match their lines when images were skipped.
7. **Report the value with its scale.**
   - v1 gives the log of the squared Fréchet distance by default.
   - `use_paper_log` gives the log of the distance, as in the paper's Eq. 3. That is exactly half the default.
   - v0 gives the raw distance.
