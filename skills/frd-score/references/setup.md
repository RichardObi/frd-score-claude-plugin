# Setting up frd-score

FRD runs in a Python 3.10+ environment with `frd-score` and `pyradiomics`. `python-helpers.md` says how Claude runs it; `frd_check_setup` reports the installed versions and where outputs go.

## Install options

Always ask the user before installing on their computer: it downloads packages from PyPI and GitHub and creates an environment in their home folder. In a disposable code sandbox, install directly.

**pip in a dedicated virtual environment (macOS / Linux):**

```bash
python3 -m venv ~/.frd-score/venv
~/.frd-score/venv/bin/python -m pip install --upgrade pip
~/.frd-score/venv/bin/python -m pip install "frd-score==1.0.1" \
  "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" \
  matplotlib scikit-learn
```

On Windows (Command Prompt):

```bat
py -3 -m venv %USERPROFILE%\.frd-score\venv
%USERPROFILE%\.frd-score\venv\Scripts\python.exe -m pip install "frd-score==1.0.1" "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" matplotlib scikit-learn
```

**conda (no compiler needed):**

```bash
conda create -y -n frd -c conda-forge python=3.12 frd-score matplotlib scikit-learn
```

**Check** (with the environment's Python):

```bash
~/.frd-score/venv/bin/python -c "import frd_score, radiomics; print('ok')"
```

## Why pyradiomics comes from GitHub

The PyPI release of pyradiomics does not install on Python 3.10 or newer. frd-score pins a known-good commit (`8ed5793`) of the pyradiomics repository, and so does this plugin. conda-forge ships a working build.

## Which Python to use

Use the first Python that can import `frd_score` and `radiomics`: the environment the user names, then `~/.frd-score/venv` (the recommended location), then a conda environment named `frd`, then `python3` / `python` on PATH. Check with `frd_check_setup` after installing.

## Where outputs go

Each run writes its plots, CSVs and results to its own folder, named by date, time and tool, inside `output_dir` (default: `frd_outputs` in the working folder), so nothing is overwritten and nothing is written next to the user's data. `frd_save_stats` writes only the `.npz` path it is given, and refuses to overwrite.

## Troubleshooting

- **Compiler errors installing pyradiomics:** on macOS install the command line tools (`xcode-select --install` in Terminal); on Windows install Visual Studio Build Tools ("Desktop development with C++"); or use conda.
- **`matplotlib` or `scikit-learn` missing:** only needed for `interpret: true` and dataset-level OOD; install them into the FRD environment with pip.
- **A sandbox cannot reach GitHub:** use conda-forge if available; otherwise tell the user that FRD can't be installed there and suggest running it on their computer.
- **frd-score already installed elsewhere:** use that environment's Python to run the helper.
- **`python3` not found or does nothing (Windows):** `python3` may be a Microsoft Store alias. Install Python from python.org and use `py -3`, or turn off the `python3.exe` App Execution Alias (Settings → Apps → Advanced app settings).
- **`RuntimeError` about starting a new process before bootstrapping (macOS, Windows):** a script called the helper outside `if __name__ == "__main__":`; add that guard, or use the helper's shell form.
- **A job seems slow:** feature extraction grows linearly with the number of images; 3D volumes and large 2D images take longest. The `[frd] features k/n` lines on stderr show progress; stop a background run by ending its process. Use `num_workers` on machines with many cores and `resize_size` for large 2D images (the same value for everything you compare).
