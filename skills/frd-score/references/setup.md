# Setting up frd-score

The plugin's MCP server needs only Python 3.8+ (`python3` on PATH) to start. The FRD calculation runs in a separate Python 3.10+ environment with `frd-score` and `pyradiomics`. `frd_check_setup` reports which environment it found, where outputs go, and the exact install commands for the user's operating system.

## Where the server looks

It uses the first Python that can import `frd_score` and `radiomics`:

1. The plugin setting **Python for FRD** (or the `FRD_PYTHON` environment variable)
2. `~/.frd-score/venv` (the recommended location)
3. A conda environment named `frd` under `~/miniforge3`, `~/mambaforge`, `~/miniconda3` or `~/anaconda3`
4. The Python running the server, then `python3` / `python` on PATH

After installing, call `frd_check_setup` again; no restart is needed.

## Install options

Always ask the user before installing: it downloads packages from PyPI and GitHub and creates an environment in their home folder.

**pip in a dedicated virtual environment (macOS / Linux):**

```bash
python3 -m venv ~/.frd-score/venv
~/.frd-score/venv/bin/python -m pip install --upgrade pip
~/.frd-score/venv/bin/python -m pip install "frd-score==1.0.1" \
  "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" \
  matplotlib scikit-learn
```

On Windows use `py -3 -m venv %USERPROFILE%\.frd-score\venv` and `%USERPROFILE%\.frd-score\venv\Scripts\python.exe` instead.

**conda (no compiler needed):**

```bash
conda create -y -n frd -c conda-forge python=3.12 frd-score matplotlib scikit-learn
```

## Why pyradiomics comes from GitHub

The PyPI release of pyradiomics does not install on Python 3.10 or newer. frd-score pins a known-good commit (`8ed5793`) of the pyradiomics repository, and so does this plugin. conda-forge ships a working build.

## Where outputs go

Each run writes its plots and CSVs to its own folder (named by date, tool and job), inside the first of: the tool's `output_dir` argument, the plugin setting **Output folder**, `frd_outputs` in the current project, or `~/frd-score-outputs`. Nothing is written next to the user's data and nothing is overwritten. `frd_save_stats` writes only the `.npz` path it is given, and refuses to overwrite.

## Troubleshooting

- **Compiler errors installing pyradiomics:** on macOS run `xcode-select --install`; on Windows install Visual Studio Build Tools ("Desktop development with C++"); or use conda.
- **`matplotlib` or `scikit-learn` missing:** only needed for `interpret: true` and dataset-level OOD: `<env python> -m pip install matplotlib scikit-learn`.
- **frd-score already installed elsewhere:** set the plugin's **Python for FRD** setting to that environment's Python (in Claude Code: `/plugin` → frd-score → configure; or `export FRD_PYTHON=/path/to/python` before starting Claude Code).
- **The server does not start (`python3` not found):** install Python 3 from python.org. On Windows, `python3` may be a Microsoft Store alias that does nothing: install Python from the Microsoft Store, or from python.org and turn off the `python3.exe` App Execution Alias (Settings → Apps → Advanced app settings), so the real interpreter is found. Until then, use the CLI fallback.
- **A job seems stuck:** `frd_job_status` shows the stage and images done. Feature extraction grows linearly with the number of images; 3D volumes and large 2D images take longest. Use `num_workers` on machines with many cores, `resize_size` for large 2D images, or cancel with `frd_cancel_job`.
