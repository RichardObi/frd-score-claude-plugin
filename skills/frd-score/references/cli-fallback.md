# Running FRD without the MCP tools

Use this when the plugin's `frd-score` tools are not available, for example in claude.ai chat with code execution, or when the user prefers a terminal.

## Install

In a sandbox, or in the user's environment after asking:

```bash
pip install "frd-score==1.0.1" \
  "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" \
  matplotlib "scikit-learn<1.7"
```

In claude.ai chat, the user's images must be uploaded to the conversation first. Tell them that this sends the images to the chat, and suggest Claude Code or Cowork with this plugin for patient data, so images stay on their computer.

## CLI

```bash
# FRD v1 between a reference (real) folder and a comparison folder
python -m frd_score path/to/real path/to/synthetic

# With masks (same count as the images; paired by sorted file name)
python -m frd_score path/to/real path/to/synthetic -m path/to/real_masks path/to/synthetic_masks

# Rank the features that differ most and save plots
python -m frd_score path/to/real path/to/synthetic --interpret --interpret_dir frd_outputs/interpretability

# Out-of-domain detection (per image, then dataset level)
python -m frd_score ood path/to/reference path/to/test --seed 0
python -m frd_score ood path/to/reference path/to/test --detection_type dataset
```

## Python

```python
from frd_score import compute_frd

value = compute_frd(["path/to/real", "path/to/synthetic"])                    # v1, log(d_F^2)
value = compute_frd(["path/to/real", "path/to/synthetic"], use_paper_log=True)  # log(d_F), paper Eq. 3
```

## Known issues in frd-score 1.0.1 (the MCP tools handle these; the CLI does not)

- **`--interpret` with scikit-learn 1.7 or newer** fails (`TSNE` no longer accepts `n_iter`). Install `"scikit-learn<1.7"` for the CLI.
- **`.npz` vs `.npz` in v1** can hang when a feature is constant within one set (stored as NaN). Compare folders instead.
- **OOD CSV file names:** if any test image is skipped (empty mask) or dropped (NaN features), the file names in `ood_predictions.csv` shift against the scores. Check that the CSV row count matches the number of test images.
- **Unseeded sample matching:** `match_sample_count` uses NumPy's global random state; call `numpy.random.seed(...)` first for reproducible values.
- **`save_features`** writes CSVs into the parent folder of the image folders.
