# Statistics files (frd_save_stats)

Read `computing.md` first. This file is written for frd-score 1.0.1. The functions are in the same part of the package as those in `computing-frd-value.md`.

## frd_save_stats (image folder, statistics file)

`save_frd_stats` saves the statistics of one folder. Its first argument is a list: the image folder, then the new statistics file. Never write over a file that is already there. The file can contain NaN values for features that are the same for every image in the set.

## Comparing two statistics files

- In v1, frd-score does not accept two statistics files with its default settings, and 1.0.1 can stop with an exception or never finish when a file contains NaN features. So compute it yourself:
  1. Read the two items in each file: the vector of feature means and the covariance matrix.
  2. Keep the features whose mean and whose own variance are valid numbers in both files.
  3. Run `calculate_frechet_distance` on those features. Its arguments are the means and covariance of the first file, then those of the second.
  4. Take the log. For the paper's convention, take half of it.
- If the two files have different numbers of features, they cannot be compared. Say so.
- Each file was normalised by its own set, so this comparison misses shifts in feature means. Prefer folders whenever both sets are available.
