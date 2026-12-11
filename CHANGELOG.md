# Changelog

## 1.2.0

- The directory now refuses install steps, shell commands, package-manager names, variables and web addresses in a plugin's text. So the skill no longer ships the Python helper or command lines: `references/computing.md` describes in words how Claude carries out each procedure with the frd-score package, including the workarounds for frd-score 1.0.1. The setup instructions moved into it.
- Citations in the skill are plain text with DOIs, without links.
- README: setup is described in words, and the citation is plain text.

## 1.1.3

- The skill describes only what this edition contains: the tools are Python functions that Claude writes from `skills/frd-score/references/python-helpers.md` and runs in its shell or code sandbox. Text about other ways to install or run FRD tools was removed.

## 1.1.2

- No bundled icon image: the listing icon is managed in the directory.

## 1.1.1

- First skill-only edition: the tools as one Python helper (`frd_check_setup`, `frd_inspect_inputs`, `frd_compute`, `frd_detect_ood`, `frd_nearest_reference`, `frd_compare_pairs`, `frd_save_stats`, `frd_estimate_time`) that gives the published FRD values from frd-score and fixes or works around these frd-score 1.0.1 issues: interpretation with scikit-learn 1.7 or newer, `.npz` comparisons with NaN features, OOD file names that shift when images are skipped, unseeded sample matching, feature CSVs written next to the data, and mask folders whose counts don't match.
- Applications with their published evidence (generator evaluation, out-of-domain detection, corruption and adversarial screening, abnormality scoring, explaining differences, pretraining-data selection, segmentation QC), interpretation guidance with effect sizes, setup and privacy notes.
