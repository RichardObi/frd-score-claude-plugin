# Setting up frd-score

FRD runs in a Python 3.10+ environment with `frd-score` and `pyradiomics`. That is all the skill-only install needs (see `python-helpers.md` for how Claude runs it). The full plugin from GitHub adds an MCP server, which needs only Python 3.8+ (`python3` on PATH) to start and then finds the FRD environment by itself; `frd_check_setup` reports which environment it found, where outputs go, and the exact install commands for the user's operating system.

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

## Where the MCP server looks (full plugin only)

It uses the first Python that can import `frd_score` and `radiomics`:

1. The plugin setting **Python for FRD** (or the `FRD_PYTHON` environment variable)
2. `~/.frd-score/venv` (the recommended location)
3. A conda environment named `frd` under `~/miniforge3`, `~/mambaforge`, `~/miniconda3` or `~/anaconda3`
4. The Python running the server, then `python3` / `python` on PATH

After installing, call `frd_check_setup` again; no restart is needed.

## Where outputs go

Each run writes its plots, CSVs and results to its own folder, named by date, time and tool, so nothing is overwritten and nothing is written next to the user's data. MCP tools: inside the first of the tool's `output_dir` argument, the plugin setting **Output folder**, `frd_outputs` in the current project, or `~/frd-score-outputs`. Python helper: inside `output_dir`, or `frd_outputs` in the working folder. `frd_save_stats` writes only the `.npz` path it is given, and refuses to overwrite.

## Troubleshooting

- **Compiler errors installing pyradiomics:** on macOS install the command line tools (`xcode-select --install` in Terminal); on Windows install Visual Studio Build Tools ("Desktop development with C++"); or use conda.
- **`matplotlib` or `scikit-learn` missing:** only needed for `interpret: true` and dataset-level OOD; install them into the FRD environment with pip.
- **A sandbox cannot reach GitHub:** use conda-forge if available; otherwise tell the user that FRD can't be installed there and suggest running it on their computer.
- **frd-score already installed elsewhere:** use that environment's Python. For the MCP server, set the plugin's **Python for FRD** setting to it (in Claude Code: `/plugin` → frd-score → configure; or set the `FRD_PYTHON` environment variable to that Python before starting Claude Code).
- **The MCP server does not start (`python3` not found):** install Python 3 from python.org. On Windows, `python3` may be a Microsoft Store alias that does nothing: install Python from the Microsoft Store, or from python.org and turn off the `python3.exe` App Execution Alias (Settings → Apps → Advanced app settings), so the real interpreter is found. Until then, use the Python helper.
- **`RuntimeError` about starting a new process before bootstrapping (macOS, Windows):** a script called the helper outside `if __name__ == "__main__":`; add that guard, or use the helper's shell form.
- **A job seems slow:** feature extraction grows linearly with the number of images; 3D volumes and large 2D images take longest. MCP: `frd_job_status` shows the stage and images done, `frd_cancel_job` stops it. Helper: the `[frd] features k/n` lines on stderr show progress. Use `num_workers` on machines with many cores and `resize_size` for large 2D images (the same value for everything you compare).
