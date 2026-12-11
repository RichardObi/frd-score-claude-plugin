# Running FRD with Python (no MCP tools needed)

Use this when the `frd_*` MCP tools are not in your tool list: the skill-only install from the plugin directory, claude.ai or Claude with a code sandbox, or a terminal. The helper below gives you the same seven tools as Python functions, with the same names, arguments and result fields, and it fixes the frd-score 1.0.1 issues listed at the end. Everything in `SKILL.md` and the other references applies unchanged.

## 1. Decide where the code runs

Run frd-score where the images are.

- **On the user's computer** (Claude Code, or Claude with a shell on the user's computer): images never leave it. Prefer this for patient data.
- **In a cloud code sandbox** (claude.ai): the user must upload the images to the conversation first. Before asking for an upload, tell the user that this sends the images to the chat, and for identifiable patient data suggest running locally instead.

## 2. Check and install

Check first (any Python 3.10 or newer):

```bash
python -c "import frd_score, radiomics; print('frd-score ready')"
```

If that fails, **ask the user before installing** on their computer (it downloads packages from PyPI and GitHub); in a disposable sandbox you can go ahead. Use a dedicated environment on the user's machine:

```bash
python3 -m venv ~/.frd-score/venv
~/.frd-score/venv/bin/python -m pip install "frd-score==1.0.1" \
  "pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@8ed5793" \
  matplotlib scikit-learn
```

In a sandbox, run the same `pip install` line in its Python (add `--break-system-packages` if pip asks for it). conda alternative, no compiler needed:

```bash
conda create -y -n frd -c conda-forge python=3.12 frd-score matplotlib scikit-learn
```

Windows commands, compiler errors and other problems: `setup.md`.

## 3. Write the helper file

Write the code block at the end of this file, unchanged, to `frd_helpers.py` in the working folder (not inside the user's image folders). Extract it rather than retyping it; this file's path is in the skill's folder, which you see when the skill loads:

```python
import pathlib
md = pathlib.Path("PATH/TO/skills/frd-score/references/python-helpers.md").read_text(encoding="utf-8")
code = md.rsplit("<!-- frd_helpers.py -->", 1)[1].split("```python\n", 1)[1].split("\n```", 1)[0]
pathlib.Path("frd_helpers.py").write_text(code + "\n", encoding="utf-8")
```

Then check it; the result should include `"ready": true`:

```bash
python frd_helpers.py frd_check_setup
```

## 4. Call the tools

From a shell, with the same JSON arguments you would give the MCP tool. The result is printed as JSON and also saved as `result.json` in the run's own folder:

```bash
python frd_helpers.py frd_inspect_inputs '{"paths": ["/data/real", "/data/synthetic"]}'
python frd_helpers.py frd_compute '{"reference_path": "/data/real", "comparison_path": "/data/synthetic", "interpret": true}'
python frd_helpers.py frd_detect_ood '{"reference_path": "/data/train", "test_path": "/data/new_site", "id_dist_assumption": "counting"}'
python frd_helpers.py frd_nearest_reference '{"references": {"healthy": "/data/healthy", "abnormal": "/data/abnormal"}, "test_path": "/data/cases"}'
python frd_helpers.py frd_compare_pairs '{"source_path": "/data/inputs", "output_path": "/data/outputs"}'
python frd_helpers.py frd_save_stats '{"image_path": "/data/real", "output_npz": "/data/real_stats.npz"}'
```

Or from Python, in a script or notebook in the same folder:

```python
from frd_helpers import *
r = frd_compute(reference_path="/data/real", comparison_path="/data/synthetic", interpret=True)
print(r["frd"], r["images_used"], r["interpretation"]["top_changed_features"][:5])
```

On macOS and Windows, put calls in a script under `if __name__ == "__main__":` (frd-score uses multiprocessing). Use absolute paths, and quote JSON for the user's shell (on Windows `cmd`, use double quotes outside and `\"` inside).

## 5. Long runs

Feature extraction takes about 0.2 to 1 s per 2D image and several seconds per 3D volume, per CPU core used. Before a large run, estimate:

```bash
python frd_helpers.py frd_estimate_time '{"image_path": "/data/synthetic"}'
```

If the whole job could take more than a few minutes (your shell or sandbox may stop long commands), run it in the background and check the log:

```bash
nohup python frd_helpers.py frd_compute '{"reference_path": "/data/real", "comparison_path": "/data/synthetic"}' > frd_run.json 2> frd_run.log &
tail -n 2 frd_run.log     # "[frd] features 120/400 images (95 s)"
```

The run is finished when `frd_run.json` holds the result. Tell the user what is running and roughly how long it will take. Run one large job at a time: each uses all but two CPU cores (`num_workers` to change that).

## 6. Results and files

Results have the fields described in `interpreting-frd.md`: `frd`, `scale`, `images_found`, `images_used`, `images_skipped`, `interpretation` (top changed features as effect sizes, share by feature class and by filter), OOD `threshold`, `nfrd`, `most_out_of_domain`, and so on. Each call writes into a new folder `frd_outputs/<date-time>_<tool>/` (or under `output_dir`), never next to the data and never over earlier results; `frd_save_stats` writes only the `.npz` path given and refuses to overwrite.

One helper-only extra: `frd_estimate_time(image_path, n=8)`. The MCP-only arguments `wait_seconds`, `timeout_seconds` and `return_plots` are accepted and ignored; look at the plot files listed under `plots` instead.

## 7. What the helper fixes in frd-score 1.0.1

The published FRD values are unchanged (the helper calls `frd_score.compute_frd` and frd-score's own extraction, normalisation and `detect_ood`). It also:

- makes `interpret` work with scikit-learn 1.7 and newer (frd-score passes `TSNE(n_iter=...)`, which was renamed);
- drops NaN features before comparing two `.npz` files (frd-score 1.0.1 can hang on them);
- keeps OOD file names aligned with scores when images are skipped (empty masks) or dropped (NaN features); frd-score's own CSV shifts the names;
- seeds sample matching (`match_sample_count`), which frd-score draws from NumPy's global random state;
- writes `save_features` CSVs into the run folder instead of the parent of the image folders;
- refuses mask folders whose file count differs from the image folder (frd-score only warns and then pairs by sorted order);
- reports images skipped for empty masks (one voxel or fewer) and dropped for NaN features, which frd-score only logs.

If the installed frd-score is not 1.0.1, the helper prints a warning: the published value still comes from frd-score, but the per-image tools use frd-score internals, so check the results against `frd_compute` once.

## Plain frd-score command line (without the helper)

For a quick FRD value only (v1, log(d_F²); add `-m real_masks synthetic_masks` for masks):

```bash
python -m frd_score /data/real /data/synthetic
```

Its `--interpret` needs `scikit-learn<1.7`, and its `ood` subcommand has the file-name issue above, so prefer the helper.

## The helper

<!-- frd_helpers.py -->
```python
"""frd_helpers.py: Frechet Radiomic Distance tools as Python functions (tested with frd-score 1.0.1).

Functions: frd_check_setup, frd_inspect_inputs, frd_compute, frd_detect_ood,
frd_nearest_reference, frd_compare_pairs, frd_save_stats, frd_estimate_time.

From Python:  from frd_helpers import *; frd_compute(reference_path=..., comparison_path=...)
From a shell: python frd_helpers.py frd_compute '{"reference_path": "...", "comparison_path": "..."}'

Results are dicts (in a shell: JSON on stdout, also saved as result.json in the run
folder). Each run writes only into its own folder under output_dir (default
./frd_outputs). Progress lines ("[frd] ...") go to stderr. On macOS and Windows, call
the functions from a script only under `if __name__ == "__main__":`.
"""

import csv
import json
import os
import pathlib
import sys
import time

import numpy as np

FRD_SCORE_TESTED = "1.0.1"
EXTS = ["bmp", "jpg", "jpeg", "png", "tif", "tiff", "nii.gz"]  # frd-score's own list
PROGRESS = True
_BATCHES = []


# ----------------------------------------------------------------- files

def list_images(folder):
    """The files frd-score reads from a folder: top level only, sorted."""
    p = pathlib.Path(folder)
    return sorted(f for e in EXTS for f in p.glob("*." + e))


def _stem(f):
    n = os.path.basename(str(f))
    return n[:-7] if n.endswith(".nii.gz") else os.path.splitext(n)[0]


def _masks_for(images, mask_folder):
    if not mask_folder:
        return None
    masks = list_images(mask_folder)
    if len(masks) != len(images):
        raise ValueError(f"{mask_folder} has {len(masks)} masks for {len(images)} images; "
                         "frd-score pairs them by sorted file name, so the counts must match.")
    return masks


def _inspect_folder(folder, masks=None, sample=24):
    """Counts, formats, 2D/3D, sizes and colour; with masks, pairing checks."""
    from PIL import Image
    import SimpleITK as sitk

    files = list_images(folder)
    info = {"folder": str(folder), "n_images": len(files)}
    if not files:
        nested = any(True for e in EXTS for _ in pathlib.Path(folder).rglob("*." + e))
        info["warning"] = "no images at the top level" + (
            "; they are in subfolders, which frd-score does not read" if nested else "")
        return info
    sizes, dims, colour = set(), set(), False
    for f in files[:: max(1, len(files) // sample)][:sample]:
        if f.name.endswith(".nii.gz"):
            r = sitk.ImageFileReader()
            r.SetFileName(str(f))
            r.ReadImageInformation()
            size = r.GetSize()
            dims.add(3 if len(size) == 3 and size[2] > 1 else 2)
            colour |= r.GetNumberOfComponents() > 1
        else:
            with Image.open(f) as im:
                size = im.size
                colour |= im.mode in ("RGB", "RGBA", "P", "CMYK", "YCbCr", "LA")
            dims.add(2)
        sizes.add(tuple(size))
    formats = sorted({f.name.split(".", 1)[1].lower() for f in files})
    info.update(formats=formats, dims=sorted(dims), sizes_seen=sorted(sizes)[:6],
                sizes_vary=len(sizes) > 1, colour=colour)
    lows, highs, means = [], [], []
    for f in files[:: max(1, len(files) // 6)][:6]:  # raw intensities, read as frd-score reads them
        arr = sitk.GetArrayViewFromImage(sitk.ReadImage(str(f), outputPixelType=sitk.sitkFloat32))
        lows.append(float(np.min(arr)))
        highs.append(float(np.max(arr)))
        means.append(float(np.mean(arr)))
    info["intensity"] = {"min": round(min(lows), 3), "max": round(max(highs), 3),
                         "mean": round(sum(means) / len(means), 3), "files_sampled": len(means)}
    warnings = []
    if len(formats) > 1:
        warnings.append("mixed formats")
    if len(dims) > 1:
        warnings.append("2D and 3D mixed")
    if colour:
        warnings.append("colour images: frd-score converts them to greyscale")
    if len(sizes) > 1 and dims == {2}:
        warnings.append("image sizes vary: consider resize_size")
    if masks:
        m = list_images(masks)
        info["n_masks"] = len(m)
        if len(m) != len(files):
            warnings.append(f"{len(m)} masks for {len(files)} images")
        bad = sum(_stem(a) != _stem(b) for a, b in zip(files, m))
        if bad:
            warnings.append(f"{bad} image/mask names differ after sorting")
    if warnings:
        info["warnings"] = warnings
    return info


# ----------------------------------------------------------------- frd-score setup

def _log(msg):
    if PROGRESS:
        print("[frd] " + msg, file=sys.stderr, flush=True)


def frd_check_setup():
    """Versions of the packages FRD needs (None = missing), and where outputs go."""
    from importlib import metadata

    out = {"python": sys.version.split()[0]}
    for pkg in ("frd-score", "pyradiomics", "SimpleITK", "numpy", "scipy", "scikit-learn", "matplotlib"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = None
    try:
        import radiomics  # noqa: F401
        out["radiomics_imports"] = True
    except Exception as exc:
        out["radiomics_imports"] = f"no: {exc}"
    out["ready"] = bool(out["frd-score"]) and out["radiomics_imports"] is True
    out["tested_frd_score"] = FRD_SCORE_TESTED
    out["default_output_dir"] = os.path.abspath("frd_outputs")
    return out


def _frd():
    import logging
    from frd_score import frd as m

    if getattr(m, "_helpers_ready", False):
        return m
    m._ensure_radiomics()
    logging.getLogger("radiomics").setLevel(logging.ERROR)
    try:
        from importlib import metadata

        v = metadata.version("frd-score")
        if v != FRD_SCORE_TESTED:
            _log(f"warning: these helpers were tested with frd-score {FRD_SCORE_TESTED}, found {v}")
    except Exception:
        pass
    _patch_tsne(m)
    _track_pool(m)
    m._helpers_ready = True
    return m


def _patch_tsne(m):
    """frd-score 1.0.1 calls TSNE(n_iter=...); scikit-learn >= 1.7 renamed it max_iter."""
    import inspect

    tsne = getattr(m, "TSNE", None)
    if tsne is None:
        return
    params = inspect.signature(tsne.__init__).parameters
    if "n_iter" in params or "max_iter" not in params:
        return

    def tsne_compat(*a, n_iter=None, **k):
        if n_iter is not None:
            k.setdefault("max_iter", n_iter)
        return tsne(*a, **k)

    m.TSNE = tsne_compat


def _track_pool(m):
    """Make frd-score's process pool report progress and which images it skipped."""
    import multiprocessing as real_mp

    class Pool:
        def __init__(self, processes=None, *a, **k):
            self._pool = real_mp.Pool(processes, *a, **k)
            self._n = processes or real_mp.cpu_count()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self._pool.__exit__(*exc)

        def __getattr__(self, name):
            return getattr(self._pool, name)

        def map(self, func, iterable, chunksize=None):
            items = list(iterable)
            total = len(items)
            chunksize = chunksize or max(1, min(8, total // (self._n * 4) or 1))
            out, t0, step = [], time.time(), max(1, total // 20)
            for i, r in enumerate(self._pool.imap(func, items, chunksize), 1):
                out.append(r)
                if i % step == 0 or i == total:
                    _log(f"features {i}/{total} images ({time.time() - t0:.0f} s)")
            _BATCHES.append({"files": [str(x[0]) for x in items], "ok": [r is not None for r in out]})
            return out

    class MP:
        def __getattr__(self, name):
            return getattr(real_mp, name)

    proxy = MP()
    proxy.Pool = Pool
    m.mp = proxy


# ----------------------------------------------------------------- interpretation

def _feature_parts(name):
    """(filter, class): 'wavelet-LL_glcm_Correlation' -> ('wavelet-LL', 'glcm'),
    'glcm_Correlation' -> ('original', 'glcm')."""
    if name.startswith("diagnostics_"):
        return "diagnostics", "diagnostics"
    parts = name.split("_")
    if len(parts) >= 3:
        return parts[0], parts[1]
    return "original", parts[0]


def effect_sizes(a, b, names, top_k=20):
    """Per feature: (mean of b - mean of a) / SD of both sets pooled, ranked by size.
    |effect_size| near 2 means the sets barely overlap on that feature."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    delta = np.nanmean(b, 0) - np.nanmean(a, 0)
    pooled = np.nanstd(np.concatenate([a, b]), 0)
    ok = np.isfinite(delta) & np.isfinite(pooled) & (pooled > 0)
    eff = np.where(ok, delta / np.where(ok, pooled, 1), 0.0)
    order = [i for i in np.argsort(-np.abs(eff)) if ok[i]]
    total = float(np.abs(eff[ok]).sum())
    top = []
    for i in order[:top_k]:
        flt, cls = _feature_parts(names[i])
        top.append({"feature": names[i], "filter": flt, "class": cls, "effect_size": round(float(eff[i]), 3),
                    "comparison_is": "higher" if eff[i] > 0 else "lower"})
    out = {"top_changed_features": top, "n_features": int(ok.sum())}
    if total:
        out["features_for_half_of_total_change"] = int(
            np.searchsorted(np.cumsum(np.abs(eff[order])) / total, 0.5) + 1)
        by_class, by_filter = {}, {}
        for i in np.where(ok)[0]:
            flt, cls = _feature_parts(names[i])
            by_class[cls] = by_class.get(cls, 0.0) + float(abs(eff[i]))
            flt = flt.split("-")[0]
            by_filter[flt] = by_filter.get(flt, 0.0) + float(abs(eff[i]))
        share = lambda d: {k: round(v / total, 3) for k, v in sorted(d.items(), key=lambda kv: -kv[1])}
        out["share_of_change_by_feature_class"] = share(by_class)
        out["share_of_change_by_filter"] = share(by_filter)
    return out


# ----------------------------------------------------------------- run folders

def _run_dir(output_dir, tool):
    """A new folder for this run: <output_dir>/<YYYYmmdd-HHMMSS>_<tool>[_n]."""
    base = os.path.abspath(output_dir or "frd_outputs")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path, n = os.path.join(base, f"{stamp}_{tool}"), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(base, f"{stamp}_{tool}_{n}")
    os.makedirs(path)
    return path


def _finish(run_dir, res):
    res["output_dir"] = run_dir
    with open(os.path.join(run_dir, "result.json"), "w") as fh:
        json.dump(res, fh, indent=2, default=str)
    return res


_IGNORED = {"return_plots", "wait_seconds", "timeout_seconds"}  # accepted for compatibility; no effect here


def _settings(kw):
    return {k: v for k, v in kw.items() if v is not None and k not in _IGNORED}


# ----------------------------------------------------------------- tools

def frd_inspect_inputs(paths, mask_pairs=None):
    """Check folders before computing: counts, formats, 2D/3D, sizes, colour, mask pairing.
    mask_pairs: [[image_folder, mask_folder], ...]."""
    masks = {os.path.abspath(i): m for i, m in (mask_pairs or [])}
    out = []
    for p in paths:
        if str(p).endswith(".npz"):
            with np.load(p) as f:
                mu = f["mu"]
                out.append({"npz": str(p), "n_features": int(mu.shape[0]),
                            "features_nan": int((~np.isfinite(mu)).sum())})
        else:
            out.append(_inspect_folder(p, masks.get(os.path.abspath(p))))
    res = {"inputs": out}
    stats = [(i["folder"], i["intensity"]) for i in out if i.get("intensity")]
    warnings = []
    for name_b, b in stats[1:]:
        name_a, a = stats[0]
        range_a, range_b = a["max"] - a["min"], b["max"] - b["min"]
        widest = max(range_a, range_b)
        if widest > 0 and (min(range_a, range_b) * 1.5 < widest or abs(a["mean"] - b["mean"]) > 0.25 * widest):
            warnings.append(
                f"Raw intensities differ between {name_a} and {name_b} (see 'intensity'). FRD responds to bit depth, "
                "windowing and normalisation: if this comes from how the images were exported, prepare both sets the "
                "same way first.")
    if warnings:
        res["warnings"] = warnings
    return res


def frd_compute(reference_path, comparison_path, reference_masks_path=None, comparison_masks_path=None,
                interpret=False, seed=0, output_dir=None, **kw):
    """The published FRD, computed by frd_score.compute_frd, seeded, in its own run folder.

    reference_path is what "good" means (real, training or target data); in v1 its
    statistics normalise both sets. Two .npz files from frd_save_stats also work.
    kw go to compute_frd: frd_version ("v1"), use_paper_log, match_sample_count,
    means_only, exclude_features, resize_size, num_workers, image_types, features,
    save_features. Always returns the features that differ most ("interpretation");
    interpret=True adds frd-score's plots.
    """
    paths = [str(reference_path), str(comparison_path)]
    if any(p.endswith(".npz") for p in paths):
        if not all(p.endswith(".npz") for p in paths):
            raise ValueError("Compare two folders or two .npz files, not one of each.")
        return _npz_compute(paths, **_settings(kw))
    m = _frd()
    kw = _settings(kw)
    masks = [reference_masks_path, comparison_masks_path]
    if any(masks):
        for img, msk in zip(paths, masks):
            _masks_for(list_images(img), msk)
        kw["paths_masks"] = [str(x) if x else None for x in masks]
    run_dir = _run_dir(output_dir, "compute")
    np.random.seed(seed)  # frd-score 1.0.1 subsamples with NumPy's global random state
    del _BATCHES[:]
    cap = {}
    orig = (m.calculate_feature_statistics, m.save_features_to_csv)

    def stats(*a, **k):
        r = orig[0](*a, **k)
        cap["normed"], cap["names"] = r[2], list(r[3])
        return r

    def csv_here(path, *a, **k):  # frd-score 1.0.1 writes these next to the data
        return orig[1](os.path.join(run_dir, os.path.basename(path)), *a, **k)

    m.calculate_feature_statistics, m.save_features_to_csv = stats, csv_here
    t0 = time.time()
    try:
        value = m.compute_frd(paths, interpret=interpret,
                              interpret_dir=os.path.join(run_dir, "interpretability"), **kw)
    finally:
        m.calculate_feature_statistics, m.save_features_to_csv = orig
    version = kw.get("frd_version", "v1")
    res = {"frd": float(value), "frd_version": version,
           "scale": "raw" if version == "v0" else ("log(d_F)" if kw.get("use_paper_log") else "log(d_F^2)"),
           "seconds": round(time.time() - t0, 1), "seed": seed,
           "settings": {k: v for k, v in kw.items() if k != "paths_masks"},
           "masks": kw.get("paths_masks")}
    if len(_BATCHES) == 2:
        res["images_found"] = [len(b["files"]) for b in _BATCHES]
        res["images_skipped"] = [[os.path.basename(f) for f, ok in zip(b["files"], b["ok"]) if not ok]
                                 for b in _BATCHES]
    if "normed" in cap:
        res["images_used"] = [int(x.shape[0]) for x in cap["normed"]]
        res["interpretation"] = effect_sizes(cap["normed"][0], cap["normed"][1], cap["names"])
    plots = pathlib.Path(run_dir, "interpretability")
    if plots.is_dir():
        res["plots"] = sorted(str(p) for p in plots.glob("*.png"))
    return _finish(run_dir, res)


def _npz_compute(paths, frd_version="v1", use_paper_log=False, means_only=False, **_):
    """FRD between two saved statistics files, dropping NaN features first
    (frd-score 1.0.1 can hang on them)."""
    m = _frd()
    loaded = []
    for p in paths:
        with np.load(p) as f:
            loaded.append((f["mu"][:], f["sigma"][:]))
    (mu1, s1), (mu2, s2) = loaded
    if mu1.shape != mu2.shape:
        raise ValueError(f"Feature counts differ ({mu1.shape[0]} vs {mu2.shape[0]}): "
                         "the files were made with different settings or versions.")
    keep = np.isfinite(mu1) & np.isfinite(mu2) & np.isfinite(np.diag(s1)) & np.isfinite(np.diag(s2))
    ix = np.ix_(keep, keep)
    d2 = float(m.calculate_frechet_distance(mu1[keep], s1[ix], mu2[keep], s2[ix], means_only=means_only))
    if frd_version == "v0":
        value = d2
    else:
        value = float(np.log(np.sqrt(d2)) if use_paper_log else np.log(d2)) if d2 > 0 else float("-inf")
    return {"frd": value, "frd_version": frd_version,
            "scale": "raw" if frd_version == "v0" else ("log(d_F)" if use_paper_log else "log(d_F^2)"),
            "features_used": int(keep.sum()), "features_dropped_nan": int((~keep).sum()),
            "note": "each .npz was normalised on its own set, so shifts in feature means are not "
                    "captured; compare folders when you have them"}


def frd_save_stats(image_path, output_npz, masks_path=None, seed=0, output_dir=None, **kw):
    """Save one image set's statistics to .npz (to share without the images). Never overwrites."""
    if os.path.exists(output_npz):
        raise FileExistsError(f"{output_npz} exists; choose a new name.")
    m = _frd()
    kw = _settings(kw)
    if masks_path:
        _masks_for(list_images(image_path), masks_path)
        kw["paths_masks"] = [str(masks_path)]
    run_dir = _run_dir(output_dir, "save_stats")
    orig = m.save_features_to_csv
    m.save_features_to_csv = lambda path, *a, **k: orig(os.path.join(run_dir, os.path.basename(path)), *a, **k)
    np.random.seed(seed)
    try:
        m.save_frd_stats([str(image_path), str(output_npz)], **kw)
    finally:
        m.save_features_to_csv = orig
    with np.load(output_npz) as f:
        mu = f["mu"]
        res = {"npz": os.path.abspath(output_npz), "n_features": int(mu.shape[0]),
               "features_nan": int((~np.isfinite(mu)).sum())}
    if _BATCHES:
        res["images_found"] = len(_BATCHES[-1]["files"])
        res["images_skipped"] = [os.path.basename(f) for f, ok in zip(_BATCHES[-1]["files"], _BATCHES[-1]["ok"]) if not ok]
    return _finish(run_dir, res)


# ----------------------------------------------------------------- per-image tools

def _extract_sets(file_lists, mask_lists=None, frd_version="v1", resize_size=None, num_workers=None,
                  exclude_features=None, image_types=None, features=None, **_):
    """frd-score's own extraction for several image lists. Returns raw features,
    names and, for each list, the files actually used (in order)."""
    m = _frd()
    mask_lists = mask_lists or [None] * len(file_lists)
    _, _, feats_cfg, image_types, _ = m._resolve_defaults(frd_version, None, None, features, image_types)
    dim = m._detect_image_dimensionality(file_lists[0]) if frd_version == "v1" else 2
    extractor = m.get_feature_extractor(frd_version=frd_version, features=feats_cfg,
                                        image_dim=dim, image_types=image_types)
    raws, used, names = [], [], None
    for files, masks in zip(file_lists, mask_lists):
        if not files:
            raise ValueError("An image set is empty (frd-score reads only the top level of a folder).")
        del _BATCHES[:]
        arr, dicts, _ = m.compute_features(files, extractor, masks=masks, resize_size=resize_size,
                                           num_workers=num_workers, frd_version=frd_version)
        ok = _BATCHES[-1]["ok"] if _BATCHES else [True] * len(files)
        raws.append(np.asarray(arr, float))
        used.append([str(f) for f, k in zip(files, ok) if k])
        names = list(dicts[0].keys())
    if exclude_features:
        raws, names = m._apply_exclude_features(raws, names, exclude_features)
    for i, x in enumerate(raws):  # frd-score v1 drops images with any NaN feature
        keep = ~np.isnan(x).any(1)
        raws[i], used[i] = x[keep], [f for f, k in zip(used[i], keep) if k]
    return raws, list(names), used


def _drop_bad_columns(arrays, names):
    bad = np.zeros(arrays[0].shape[1], bool)
    for a in arrays:
        bad |= ~np.isfinite(a).all(0)
    return [a[:, ~bad] for a in arrays], [n for n, b in zip(names, bad) if not b]


def frd_estimate_time(image_path, n=8, **kw):
    """Time feature extraction on n images and extrapolate to the folder."""
    files = list_images(image_path)
    t0 = time.time()
    _extract_sets([files[:n]], **kw)
    per = (time.time() - t0) / max(1, min(n, len(files)))
    return {"images": len(files), "seconds_per_image": round(per, 2),
            "estimated_seconds_for_folder": round(per * len(files))}


def frd_detect_ood(reference_path, test_path, reference_masks_path=None, test_masks_path=None,
                   detection_type="image", id_dist_assumption="gaussian", use_val_set=False, val_frac=0.1,
                   top_k=10, seed=0, output_dir=None, **kw):
    """Per-image out-of-domain scores (FRD paper Eq. 4) with a threshold, and dataset-level
    nFRD, computed with frd-score's detect_ood on its own v1 normalisation; the CSV's file
    names stay aligned with the scores even when images are skipped.
    id_dist_assumption: "gaussian" (frd-score's default: mean + 1.645 SD of the reference
    scores), "counting" (empirical 95th percentile, the paper's Eq. 5) or "t".
    use_val_set holds out val_frac of the reference images to set the threshold.
    Both detection types are always computed; detection_type is accepted for parity."""
    if kw.get("frd_version", "v1") != "v1":
        raise ValueError("OOD detection uses FRD v1.")
    m = _frd()
    files = [list_images(reference_path), list_images(test_path)]
    mlists = [_masks_for(f, mk) for f, mk in zip(files, (reference_masks_path, test_masks_path))]
    raws, names, used = _extract_sets(files, mlists, **_settings(kw))
    base = raws[0].astype(np.float32)
    normed = [m.z_score_normalize(x.astype(np.float32), 0, 1, feature_names=names, base_distribution=base,
                                  replace_nan=False, handle_std_zero=False) for x in raws]
    normed, names = _drop_bad_columns(normed, names)
    run_dir = _run_dir(output_dir, "detect_ood")
    fn = [os.path.basename(f) for f in used[1]]
    r = m.detect_ood(normed, "image", val_frac, use_val_set, id_dist_assumption,
                     output_dir=run_dir, seed=seed, filenames=fn)
    nfrd = m.detect_ood(normed, "dataset", val_frac, use_val_set, id_dist_assumption,
                        output_dir=run_dir, seed=seed)["nfrd"]
    scores, flagged, pv = (np.asarray(r[k]) for k in ("scores", "predictions", "p_values"))
    ref_scores = np.linalg.norm(normed[0] - normed[0].mean(0), axis=1)
    order = np.argsort(-scores)
    row = lambda i: {"file": fn[i], "ood_score": round(float(scores[i]), 4),
                     "p_value": round(float(pv[i]), 5), "flagged": bool(flagged[i])}
    res = {"threshold": float(r["threshold"]),
           "threshold_rule": id_dist_assumption + (" on held-out reference images" if use_val_set
                                                   else " on the reference set's own scores"),
           "n_reference": len(used[0]), "n_test": len(fn), "n_flagged": int(flagged.sum()),
           "fraction_flagged": round(float(flagged.mean()), 4), "nfrd": round(float(nfrd), 4),
           "reference_score_quantiles": {q: round(float(np.percentile(ref_scores, int(q[1:]))), 3)
                                         for q in ("p50", "p95", "p99")},
           "most_out_of_domain": [row(i) for i in order[:top_k]],
           "least_out_of_domain": [row(i) for i in order[::-1][:top_k]],
           "images_found": [len(f) for f in files], "images_used": [len(u) for u in used],
           "n_features": len(names), "csv": os.path.join(run_dir, "ood_predictions.csv"), "seed": seed}
    return _finish(run_dir, res)


def frd_nearest_reference(references, test_path, top_k=10, output_dir=None, **kw):
    """Assign each test image to the nearest of several labelled reference sets (FRD paper
    Eq. 6), z-scored with the pooled reference statistics. references: {"label": folder}."""
    labels = list(references)
    if len(labels) < 2:
        raise ValueError("Give at least two labelled reference folders.")
    files = [list_images(references[k]) for k in labels] + [list_images(test_path)]
    raws, names, used = _extract_sets(files, **_settings(kw))
    pooled = np.concatenate(raws[:-1])
    mu, sd = pooled.mean(0), pooled.std(0)
    ok = np.isfinite(mu) & np.isfinite(sd) & (sd > 0)
    z = [(x[:, ok] - mu[ok]) / sd[ok] for x in raws]
    z, _ = _drop_bad_columns(z, [n for n, k in zip(names, ok) if k])
    d = np.stack([np.linalg.norm(z[-1] - r.mean(0), axis=1) for r in z[:-1]], 1)
    assign = d.argmin(1)
    srt = np.sort(d, 1)
    margin = srt[:, 1] - srt[:, 0]
    run_dir = _run_dir(output_dir, "nearest_reference")
    path = os.path.join(run_dir, "nearest_reference.csv")
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["filename", "assigned", *["distance_to_" + k for k in labels], "margin"])
        for i, f in enumerate(used[-1]):
            w.writerow([os.path.basename(f), labels[assign[i]], *np.round(d[i], 6), round(float(margin[i]), 6)])
    res = {"counts": {k: int((assign == j).sum()) for j, k in enumerate(labels)},
           "n_test": len(used[-1]), "images_used": dict(zip(labels + ["test"], [len(u) for u in used])),
           "least_certain": [{"file": os.path.basename(used[-1][i]), "margin": round(float(margin[i]), 4)}
                             for i in np.argsort(margin)[:top_k]],
           "csv": path}
    return _finish(run_dir, res)


def frd_compare_pairs(source_path, output_path, top_k=10, output_dir=None, **kw):
    """Per-image and per-feature change between paired images (same file name stem in both
    folders), e.g. a model's inputs and outputs. Units: SD of both sets pooled."""
    src = {_stem(f): f for f in list_images(source_path)}
    out = {_stem(f): f for f in list_images(output_path)}
    common = sorted(set(src) & set(out))
    if not common:
        raise ValueError("No file names match between the two folders.")
    raws, names, used = _extract_sets([[src[s] for s in common], [out[s] for s in common]], **_settings(kw))
    idx = [{_stem(f): i for i, f in enumerate(u)} for u in used]
    both = [s for s in common if s in idx[0] and s in idx[1]]
    a = raws[0][[idx[0][s] for s in both]]
    b = raws[1][[idx[1][s] for s in both]]
    sd = np.concatenate([a, b]).std(0)
    ok = np.isfinite(sd) & (sd > 0) & np.isfinite(a).all(0) & np.isfinite(b).all(0)
    a, b, names = a[:, ok], b[:, ok], [n for n, k in zip(names, ok) if k]
    change = np.sqrt((((b - a) / sd[ok]) ** 2).mean(1))
    order = np.argsort(-change)
    run_dir = _run_dir(output_dir, "compare_pairs")
    path = os.path.join(run_dir, "pair_changes.csv")
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "rms_feature_change_pooled_sd"])
        for i in order:
            w.writerow([both[i], round(float(change[i]), 6)])
    item = lambda i: {"pair": both[i], "rms_feature_change": round(float(change[i]), 4)}
    res = {"n_pairs": len(both), "unmatched_names": sorted(set(src) ^ set(out))[:20],
           "dropped_pairs": len(common) - len(both),
           "median_rms_change": round(float(np.median(change)), 4),
           "most_changed": [item(i) for i in order[:top_k]],
           "least_changed": [item(i) for i in order[::-1][:top_k]],
           "interpretation": effect_sizes(a, b, names), "csv": path}
    return _finish(run_dir, res)


# ----------------------------------------------------------------- shell use

TOOLS = {f.__name__: f for f in (frd_check_setup, frd_inspect_inputs, frd_compute, frd_save_stats,
                                  frd_detect_ood, frd_nearest_reference, frd_compare_pairs,
                                  frd_estimate_time)}


def _main():
    import contextlib

    if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
        print("usage: python frd_helpers.py TOOL '{json arguments}'\ntools: " + ", ".join(TOOLS),
              file=sys.stderr)
        sys.exit(2)
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    with contextlib.redirect_stdout(sys.stderr):  # keep stdout for the JSON result
        res = TOOLS[sys.argv[1]](**args)
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    _main()
```
