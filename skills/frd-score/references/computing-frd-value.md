# Computing the FRD value (frd_compute)

Read `computing.md` first. This file is written for frd-score 1.0.1.

## Take the exact names from the installed package

This file gives the functions and arguments of frd-score by what they do. Before the first run, list the functions in the frd part of the installed frd-score package, and read the signature and the first line of the documentation of each one. Use the names you find there. The frd part is the one file with that name in the package's folder. List only the frd part: loading every part of the package also runs its program entry, which ends with an error about missing arguments.

You need three of them:
- **The main routine.** Its documentation says that it computes the Fréchet Radiomics Distance between two image distributions. Its first argument is a list of the two folders, reference first.
- **The statistics routine.** Its documentation says that it extracts features and computes the statistics (mean and covariance) of each distribution. Its first argument is the lists of files, and it gives back four items. It is not the one that resolves folders and statistics files.
- **The CSV routine.** Its documentation says that it saves extracted feature data to a CSV file.

Arguments of the main routine that this skill uses:
- The version argument. The default, v1, is the published FRD. The other value is v0.
- The masks argument. A list with one mask folder, or None, for each image folder.
- `use_paper_log`, `match_sample_count`, `means_only` and `resize_size`, as described in the skill.
- `exclude_features`: a list with any of textural, wavelet, firstorder and shape. It has no value for the image diagnostics.
- `interpret`, with a companion argument for the plots folder.
- The argument that saves the features as CSV files.

Two facts that the signature does not show:
- The main routine has no seed argument in this version of frd-score.
- In v1 both sets are normalised with the statistics of the first set. The documentation text of the main routine names another default; the code uses the first set.

## Using your own version of a routine

Three steps below say "use your own version" of the statistics routine, the CSV routine or the t-SNE class. frd-score looks each of these up by name in its frd part every time it needs it. So:

1. Keep the original.
2. Set that name in the frd part to your version.
3. Run the main routine.
4. Set the original back, also when the run ends with an exception.

Write your version as a plain routine that takes any arguments and passes them on to the original. For the t-SNE class this matters: scikit-learn refuses a subclass that takes arguments it does not name.

## frd_compute (reference, comparison)

1. **Seed first.** For `match_sample_count`, frd-score 1.0.1 selects images with the shared number generator of its array library, and sets no seed. Seed that generator just before you run the main routine. Use seed 0 if the user gives no other seed.
2. **Run the main routine with the reference folder first.** Save the value to the run folder as soon as you have it, and the tables of step 3 with it, before any further processing. Then a later error does not cost a second run. Do not assume that libraries which this skill does not name are present.
3. **Find how many images were actually used.**
   - frd-score skips images whose mask has one voxel or fewer, and in v1 it removes images with any NaN feature. It reports this only in its log output.
   - To get the numbers, use your own version of the statistics routine while the main routine runs. Your version runs the original, takes a copy of the third and the fourth of the four items that the original gives back, and gives everything back unchanged.
   - The third item is a list with one table for each set: the normalised features, with one line for each image used and one column for each feature. The fourth item is the list of feature names. Check that the tables have as many columns as there are names.
   - Report the images found (files in the folder) and the images used (lines in the table) for each set.
   - Check the tables for an exploded feature before you use the value ("When a feature has exploded", below).
4. **Compute the interpretation every time, from those tables.**
   - Put the two tables one above the other into one joined table. For each feature: effect size = (mean in the comparison set minus mean in the reference set) ÷ the SD of that feature over all lines of the joined table (the population SD).
   - This is the SD of both sets taken together. It is not the usual within-set pooled SD. With sets of similar size the absolute effect size stays near or below 2, which is what the scale in the interpretation guide assumes. If you get values of 5 or more, you used the within-set SD.
   - Skip features whose SD is zero or not a valid number.
   - Report the twenty with the largest absolute effect size, and say for each whether the comparison set is higher or lower.
   - frd-score also prints its own list of top changed features. That list is in SDs of the reference set, and its numbers can be in the hundreds. They are not the effect sizes of this guide, and they are not a sign of the nearly constant feature issue.
   - Report how many features carry half of the total absolute effect: put the absolute effect sizes in order from largest to smallest, and count how many are needed to reach half of their total.
   - Report the share of the total by feature class and by filter. Decide both from the name, in this order:
     - A name whose first part is diagnostics is an image diagnostic, whatever follows: class diagnostics, filter diagnostics.
     - Any other name with three parts, such as wavelet-LL_glcm_Correlation: the first part is the filter (wavelet or log, followed by its band or scale), and the second part is the class.
     - A name with two parts, such as firstorder_Mean: the filter is original, and the first part is the class.
   - **When the diagnostics carry more than about a tenth of the total,** or the diagnostics for the mean, minimum and maximum of the image lead the list, the sets differ in raw intensity or in image size. Say so and give the raw intensity ranges from the inspection. Then give the shares and the top features a second time with the diagnostics columns left out, so the user sees what else differs. The FRD value itself stays as frd-score computed it.
5. **Plots (`interpret`).** frd-score writes them into its plots folder. Set that argument to the run folder.
   - With scikit-learn 1.7 or newer, the t-SNE step of frd-score 1.0.1 ends with an exception. It gives the t-SNE class its number of rounds under an old argument name, which scikit-learn has since changed.
   - The signature of the real class shows the new name. Before you run the main routine, use your own version of the t-SNE class (see "Using your own version of a routine"). Your version takes the value given under the old name, gives it to the real class under the new name, and passes every other argument on unchanged. Or run without plots, and say so.
   - Afterwards, check that the plot files exist and are not empty, and look at them before you describe them. In the t-SNE plot, D1 is the first set (the reference) and D2 is the second.
6. **CSV files of the features.** Do not use the argument that saves them, or have its files written to the run folder.
   - In 1.0.1 it writes CSV files into the folder above each image folder, next to the user's data, and its normalised CSV can list file names of other images when images were skipped.
   - If CSV files are needed, use your own version of the CSV routine, so that the files are written into the run folder. Say that names in the normalised CSV may not match their lines when images were skipped.
7. **Report the value with its scale.**
   - v1 gives the log of the squared Fréchet distance by default.
   - `use_paper_log` gives the log of the distance, as in the paper's Eq. 3. That is exactly half the default.
   - v0 gives the raw distance.

## When a feature has exploded

In v1 every feature is divided by its SD in the reference set. A feature that is nearly constant there gets enormous values in the other set, and the FRD value is then far too high (near 59 or 63 in the tests, where valid values were near 6). In the tests these were the mean or the median of the three wavelet detail bands, which are zero apart from rounding. It was seen with ten brain MRI images per set, and with 70 chest X-rays per set after `resize_size`. It can depend on which set is the reference.

1. **Detect it in every run.** In the normalised tables of step 3, find the columns with an absolute value above one million in either table. Normal values are below about 100.
2. **Say that the value from frd-score is not valid,** and name those features.
3. **Recompute the value without them,** with frd-score's own distance routine:
   - Remove those columns from both normalised tables, and change the tables to double precision.
   - Compute the mean vector and the covariance matrix (the usual sample covariance) of each table.
   - Run `calculate_frechet_distance` on them, and take the log. Its arguments are the mean and covariance of the first table, then those of the second. For the paper's convention, take half of the log.
   - Check the method first: the same steps with all columns must give the value that frd-score gave.
4. **Report it as FRD without those features,** with their number and names, next to the value that frd-score gave. Leave the same features out of every value you compare with it, baselines included, and out of the interpretation.

## Baselines of the same size

FRD rises as the sets get smaller, because several hundred features are estimated from few images. In one test on brain MRI, real vs real gave between 4 and 5 with 70 images per set, nearly 5 with 35 and nearly 6 with 17. So a baseline from two halves of the real set is higher than a baseline from two full-size sets would be, and it is not on the same footing as a value computed from the full sets. Compare only values that come from sets of the same size.

- **If a second real set of the same size exists** (held out, or another draw): real vs real with the full sets.
- **Otherwise use repeated random halves.** Do ten rounds, with seeds 0 to 9. In each round:
  1. Divide the reference set at random into a first half and a second half.
  2. Compute first half vs second half. This is the baseline.
  3. Compute the same first half vs a random selection from the comparison set with as many images as the second half.
- **Report** the median and the range of both over the ten rounds, and in how many rounds the comparison was higher than the baseline. If one round is far above the others, a feature has exploded: see the section above, and treat every round the same way. Give the full-set value too, and say that it is not on the same footing as the half-size values.
- **Where the halves live.** Each half is a folder of links or copies inside the run folder, never in the user's folders. With masks, divide the masks the same way.
- **Time.** Every round extracts the features anew, so ten rounds need roughly tenfold the time of the full-set run. Estimate it first. For sets of several hundred images, three rounds are enough.
- **Two sites or scanners.** Compute a baseline of halves for each site, and compare the value between the sites with both.
