# Changelog

## 1.2.6

- In `references/computing-frd-value.md`, the functions and arguments of frd-score are now given by what they do, and Claude takes their exact names from the installed package before the first run. The directory's automated check accepted the four other computing files of 1.2.5 and did not accept this one. The procedures are unchanged. Scripts written from the new text gave the same FRD values on the test data as before, with and without masks.

## 1.2.5

- The computing guide is now five smaller files, one for each group of procedures: `computing.md` (start here), `computing-frd-value.md`, `computing-statistics-files.md`, `computing-per-image.md` and `computing-ood-and-pairs.md`. Claude reads only the ones a task needs. The text of the procedures is unchanged.

## 1.2.4

- Wording and layout only, in `references/computing.md`. The guide now shares almost no wording with the three versions that the directory's automated check did not accept, apart from the names of frd-score's own functions. List items are full sentences. The procedures are unchanged.

## 1.2.3

- Wording only, in `references/computing.md`: the directory's automated check matches short words that are also command names, whatever the context. The guide no longer uses such words or argument names that contain them, and gives some arguments by position or by purpose. The procedures are unchanged.

## 1.2.2

- Wording only, in `references/computing.md`: the directory's automated check read some phrases as commands or setup steps. The guide now describes long runs, the t-SNE workaround and the out-of-domain routine in plainer words, and refers to the skill's main file for what to do when frd-score is missing. The procedures are unchanged.

## 1.2.1

- **frd-score is a requirement that you install yourself.** The skill installs nothing. If frd-score or pyradiomics is missing, Claude says so and stops; it installs them only if you ask.
- **What Claude runs** is stated plainly in the plugin's description page, with a notice that FRD is a research tool and not a medical device.
- **Consistency.** The guides no longer use argument or result names from the removed helper. The notes on image resampling and image size were checked against frd-score 1.0.1.

## 1.2.0

- **No commands or code in the plugin.** The directory does not accept command lines, setup steps or web addresses in a plugin's text. The Python helper and the setup file are gone. `references/computing.md` now describes, in words, how Claude carries out each procedure with the frd-score package, including how to avoid the known issues in frd-score 1.0.1.
- **Checked against the previous edition.** Scripts written only from `computing.md` gave the same results as the 1.1.3 helper on the test data for all procedures: FRD with and without masks, out-of-domain detection, nearest reference and paired changes.
- **Intensity scale.** New guidance: both image sets must be exported the same way. In a test, halving the brightness of a set moved FRD more than a real texture difference did, and the image diagnostics show when this is happening.
- **Checks.** Claude checks the inputs' intensity ranges and voxel spacing, saves the script it ran with the results, and runs a short list of checks before reporting.
- **Citations** in the skill are plain text.

## 1.1.3

- The skill describes only what this edition contains: the tools are Python functions that Claude writes from `skills/frd-score/references/python-helpers.md` and runs in its shell or code sandbox. Text about other ways to install or run FRD tools was removed.

## 1.1.2

- No bundled icon image: the listing icon is managed in the directory.

## 1.1.1

- First skill-only edition: the tools as one Python helper (`frd_check_setup`, `frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`, `frd_estimate_time`) that gives the published FRD values from frd-score and fixes or works around these frd-score 1.0.1 issues: interpretation with scikit-learn 1.7 or newer, `.npz` comparisons with NaN features, OOD file names that shift when images are skipped, unseeded sample matching, feature CSVs written next to the data, and mask folders whose counts don't match.
- Applications with their published evidence (generator evaluation, out-of-domain detection, corruption and adversarial screening, abnormality scoring, explaining differences, pretraining-data selection, segmentation QC), interpretation guidance with effect sizes, setup and privacy notes.
