"""FRD worker: runs one frd-score job inside the user's FRD Python environment.

The MCP server (frd_mcp_server.py) starts this script with the Python
interpreter that has frd-score and pyradiomics installed:

    <python> frd_worker.py <request.json> <result.json>

It reads the job from request.json, runs it with the frd-score library, and
writes a JSON result to result.json. While it runs it keeps a small progress
file up to date (path given in the request). Library output goes to this
process's own stdout/stderr, which the server writes to a log file, so it can
never corrupt the MCP stream.

This script only reads the image folders it is given and writes into the
output folder of its job. It makes no network requests and installs nothing.

Notes on frd-score internals used here (tested with frd-score 1.0.1):
- multiprocessing.Pool.map inside frd-score is wrapped so that progress can be
  reported per image and so that we know exactly which files were used
  (frd-score silently skips images whose extraction returns nothing, e.g.
  masks with <= 1 voxel, and v1 drops images with NaN features).
- interpret_frd is wrapped to capture the normalised features, so the result
  can report signed, per-feature differences.
- save_features_to_csv is wrapped so that feature CSVs go to the job's output
  folder instead of next to the user's data.
"""

import contextlib
import csv
import io
import json
import os
import pathlib
import platform
import re
import sys
import time
import traceback
import warnings

# Same extensions frd-score itself globs for (non-recursive, top level only).
IMAGE_EXTENSIONS = ["bmp", "jpg", "jpeg", "png", "tif", "tiff", "nii.gz"]


# --------------------------------------------------------------------------
# Progress reporting and file tracking
# --------------------------------------------------------------------------


class Tracker:
    """Writes progress to a JSON file and records which files survived."""

    def __init__(self, path):
        self.path = path
        self.stage = "starting"
        self.labels = []
        self.batches = []  # [{label, files, ok, nan}]
        self.total_images = 0
        self.done_images = 0
        self._last_write = 0.0

    def set_plan(self, labels, total_images):
        self.labels = list(labels)
        self.total_images = int(total_images)

    def set_stage(self, stage, force=True):
        self.stage = stage
        self.write(force=force)

    def write(self, force=False):
        if not self.path:
            return
        now = time.time()
        if not force and now - self._last_write < 0.5:
            return
        self._last_write = now
        data = {
            "stage": self.stage,
            "done": self.done_images,
            "total": self.total_images,
            "updated": now,
        }
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def run_batch(self, pool, func, items, chunksize):
        idx = len(self.batches)
        label = self.labels[idx] if idx < len(self.labels) else f"image set {idx + 1}"
        self.stage = f"extracting radiomic features: {label} ({len(items)} images)"
        self.write(force=True)
        results = []
        for r in pool.imap(func, items, chunksize):
            results.append(r)
            self.done_images += 1
            self.write()
        files = [str(it[0]) for it in items]
        ok = [r is not None for r in results]
        nan = []  # per image: names of features that came out NaN
        names = None
        for r in results:
            bad = []
            if r is not None:
                try:
                    bad = [k for k, v in r[1].items() if v != v]
                    if names is None:
                        names = list(r[1].keys())
                except Exception:
                    bad = []
            nan.append(bad)
        self.batches.append({"label": label, "files": files, "ok": ok, "nan": nan, "names": names})
        self.write(force=True)
        return results


TRACKER = Tracker(None)


def _install_pool_tracking(frd_module):
    """Replace frd-score's `mp` with a proxy whose Pool reports progress."""
    import multiprocessing as real_mp

    class TrackingPool:
        def __init__(self, processes=None, *args, **kwargs):
            self._pool = real_mp.Pool(processes, *args, **kwargs)
            self._procs = processes or real_mp.cpu_count()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self._pool.__exit__(*exc)

        def map(self, func, iterable, chunksize=None):
            items = list(iterable)
            if chunksize is None:
                chunksize = max(1, min(8, len(items) // (self._procs * 4) or 1))
            return TRACKER.run_batch(self._pool, func, items, chunksize)

        def __getattr__(self, name):
            return getattr(self._pool, name)

    class MPProxy:
        Pool = TrackingPool

        def __getattr__(self, name):
            return getattr(real_mp, name)

    frd_module.mp = MPProxy()


def _kept_names(batch, exclude_features):
    """Feature names left after frd-score's exclude_features step (None = all)."""
    names = batch.get("names")
    if not names or not exclude_features:
        return None
    try:
        import numpy as np

        _, kept = _frd()._apply_exclude_features([np.zeros((1, len(names)))], names, exclude_features)
        return set(kept)
    except Exception:
        return None


def _nan_dropped(batch, frd_version, exclude_features=None):
    """Per image: True if frd-score v1 drops it for a NaN in a feature it keeps."""
    if frd_version == "v0":
        return [False] * len(batch["files"])
    kept = _kept_names(batch, exclude_features)
    return [
        bool(ok and bad and (kept is None or any(n in kept for n in bad)))
        for ok, bad in zip(batch["ok"], batch["nan"])
    ]


def _used_files(batch, frd_version, exclude_features=None):
    """Files whose features frd-score actually used, in order."""
    dropped = _nan_dropped(batch, frd_version, exclude_features)
    return [f for f, ok, d in zip(batch["files"], batch["ok"], dropped) if ok and not d]


def _batch_report(batch, frd_version, exclude_features=None):
    dropped = _nan_dropped(batch, frd_version, exclude_features)
    skipped = [f for f, ok in zip(batch["files"], batch["ok"]) if not ok]
    nan_dropped = [f for f, d in zip(batch["files"], dropped) if d]
    report = {
        "images_found": len(batch["files"]),
        "images_used": len(batch["files"]) - len(skipped) - len(nan_dropped),
    }
    if skipped:
        report["images_skipped"] = len(skipped)
        report["skipped_examples"] = [os.path.basename(s) for s in skipped[:10]]
        report["skipped_reason"] = (
            "frd-score skipped these (for example a mask with one voxel or fewer)."
        )
    if nan_dropped:
        report["images_dropped_nan"] = len(nan_dropped)
        report["nan_examples"] = [os.path.basename(s) for s in nan_dropped[:10]]
    return report


# --------------------------------------------------------------------------
# Environment and inputs
# --------------------------------------------------------------------------


def _version_of(module_name):
    try:
        module = __import__(module_name)
    except Exception:
        return None
    return getattr(module, "__version__", "installed")


def environment_report():
    report = {
        "python": sys.executable,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "packages": {},
        "ok": False,
        "problems": [],
    }
    for name in ["frd_score", "radiomics", "numpy", "scipy", "SimpleITK", "PIL", "cv2", "matplotlib", "sklearn"]:
        report["packages"][name] = _version_of(name)
    if sys.version_info < (3, 10):
        report["problems"].append("frd-score needs Python 3.10 or newer.")
    if report["packages"]["frd_score"] is None:
        report["problems"].append("frd-score is not installed in this Python.")
    if report["packages"]["radiomics"] is None:
        report["problems"].append(
            "pyradiomics is not installed in this Python (install it from GitHub; "
            "the PyPI release does not install on Python >= 3.10)."
        )
    optional_missing = [n for n in ["matplotlib", "sklearn"] if report["packages"][n] is None]
    if optional_missing:
        report["optional_missing"] = optional_missing
    report["ok"] = not report["problems"]
    return report


def list_images(folder):
    folder = pathlib.Path(folder)
    files = []
    for ext in IMAGE_EXTENSIONS:
        files.extend(folder.glob(f"*.{ext}"))
    return sorted(set(files))


def _stem(path):
    name = os.path.basename(str(path))
    return name[:-7] if name.endswith(".nii.gz") else os.path.splitext(name)[0]


def _ext(path):
    name = os.path.basename(str(path))
    return "nii.gz" if name.endswith(".nii.gz") else os.path.splitext(name)[1].lstrip(".").lower()


def _read_header(f):
    """Size/dims/mode of one image, reading as little as possible."""
    entry = {"file": f.name}
    try:
        if f.name.endswith(".nii.gz"):
            import SimpleITK as sitk

            reader = sitk.ImageFileReader()
            reader.SetFileName(str(f))
            reader.ReadImageInformation()
            size = list(reader.GetSize())
            entry["size"] = size
            entry["dims"] = 3 if len(size) == 3 and size[2] > 1 else 2
            entry["spacing"] = [round(s, 4) for s in reader.GetSpacing()]
            entry["components"] = reader.GetNumberOfComponents()
        else:
            from PIL import Image

            with Image.open(f) as im:
                entry["size"] = list(im.size)
                entry["mode"] = im.mode
                entry["dims"] = 2
                n_frames = getattr(im, "n_frames", 1)
                if n_frames > 1:
                    entry["frames"] = n_frames
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
    return entry


def _intensity_stats(files, sample=6):
    """Raw intensity range and mean on a few files, read the way frd-score reads them."""
    try:
        import numpy as np
        import SimpleITK as sitk
    except Exception:
        return None
    step = max(1, len(files) // sample)
    lows, highs, means = [], [], []
    for f in files[::step][:sample]:
        try:
            arr = sitk.GetArrayViewFromImage(sitk.ReadImage(str(f), outputPixelType=sitk.sitkFloat32))
            lows.append(float(np.min(arr)))
            highs.append(float(np.max(arr)))
            means.append(float(np.mean(arr)))
        except Exception:
            continue
    if not means:
        return None
    return {
        "min": round(min(lows), 3),
        "max": round(max(highs), 3),
        "mean": round(sum(means) / len(means), 3),
        "files_sampled": len(means),
    }


def describe_input(path, sample=24):
    """Describe an input path the way frd-score will read it."""
    info = {"path": str(path)}
    p = pathlib.Path(path)
    if str(path).endswith(".npz"):
        info["kind"] = "npz"
        info["exists"] = p.is_file()
        return info
    info["kind"] = "folder"
    info["exists"] = p.is_dir()
    if not p.is_dir():
        return info
    files = list_images(p)
    info["n_images"] = len(files)
    counts = {}
    for f in files:
        counts[_ext(f)] = counts.get(_ext(f), 0) + 1
    info["extensions"] = counts
    if not files:
        nested = 0
        for ext in IMAGE_EXTENSIONS:
            nested += sum(1 for _ in p.rglob(f"*.{ext}"))
            if nested:
                break
        if nested:
            info["note"] = (
                "No images at the top level of this folder, but there are images in "
                "subfolders. frd-score only reads the top level of each folder."
            )
        others = sorted({f.suffix.lower() for f in p.iterdir() if f.is_file()})
        unsupported = [e for e in others if e in (".dcm", ".nii", ".nrrd", ".mha", ".mhd", ".npy")]
        if unsupported:
            info["unsupported_extensions"] = unsupported
        return info
    # Read headers of an evenly spaced sample
    step = max(1, len(files) // sample)
    headers = [_read_header(f) for f in files[::step][:sample]]
    info["sample_checked"] = len(headers)
    errors = [h for h in headers if "error" in h]
    if errors:
        info["unreadable_examples"] = errors[:5]
    sizes = sorted({tuple(h["size"]) for h in headers if "size" in h})
    info["sizes_seen"] = [list(s) for s in sizes[:6]]
    info["sizes_vary"] = len(sizes) > 1
    dims = sorted({h["dims"] for h in headers if "dims" in h})
    info["dims"] = dims[0] if len(dims) == 1 else dims
    modes = sorted({h.get("mode") for h in headers if h.get("mode")})
    if modes:
        info["pixel_modes"] = modes
    if any(m in ("RGB", "RGBA", "P", "CMYK", "YCbCr", "LA") for m in modes) or any(
        (h.get("components") or 1) > 1 for h in headers
    ):
        info["colour"] = True
    if any(h.get("frames") for h in headers):
        info["multi_frame"] = True
    stats = _intensity_stats(files)
    if stats:
        info["intensity"] = stats
    return info


def check_masks(image_folder, mask_folder):
    """frd-score pairs images and masks by sorted order: check that this is safe."""
    images = list_images(image_folder)
    masks = list_images(mask_folder)
    out = {"masks_path": str(mask_folder), "n_masks": len(masks), "n_images": len(images)}
    if not pathlib.Path(mask_folder).is_dir():
        out["error"] = f"Mask folder not found: {mask_folder}"
        return out
    if len(masks) != len(images):
        out["error"] = (
            f"{len(masks)} masks for {len(images)} images in {image_folder}. frd-score pairs "
            "masks with images by sorted file name, so the counts must match."
        )
        return out
    mismatched = [
        (os.path.basename(str(i)), os.path.basename(str(m)))
        for i, m in zip(images, masks)
        if _stem(i) != _stem(m)
    ]
    if mismatched:
        out["warning"] = (
            f"{len(mismatched)} image/mask pairs have different file names; frd-score pairs them "
            "by sorted order, so check the pairing."
        )
        out["mismatch_examples"] = mismatched[:5]
    return out


def job_inspect(req):
    out = {"inputs": [describe_input(p) for p in req["paths"]]}
    if req.get("mask_pairs"):
        out["masks"] = [check_masks(img, msk) for img, msk in req["mask_pairs"]]
    return out


# --------------------------------------------------------------------------
# Shared setup for frd-score jobs
# --------------------------------------------------------------------------


def _frd():
    from frd_score import frd as frd_module

    return frd_module


def _quiet_radiomics(frd_module):
    import logging

    frd_module._ensure_radiomics()
    logging.getLogger("radiomics").setLevel(logging.ERROR)
    try:
        frd_module.setVerbosity(60)
    except Exception:
        pass


def _seed(req):
    import numpy as np

    seed = req.get("seed")
    if seed is not None:
        np.random.seed(int(seed))


def _patch_tsne_compat(frd_module):
    """frd-score 1.0.x calls TSNE(n_iter=...); scikit-learn >= 1.7 renamed it max_iter."""
    try:
        import inspect

        tsne_cls = getattr(frd_module, "TSNE", None)
        if tsne_cls is None or getattr(tsne_cls, "_frd_compat", False):
            return
        params = inspect.signature(tsne_cls.__init__).parameters
        if "n_iter" in params or "max_iter" not in params:
            return

        def tsne_compat(*args, n_iter=None, **kwargs):
            if n_iter is not None:
                kwargs.setdefault("max_iter", n_iter)
            return tsne_cls(*args, **kwargs)

        tsne_compat._frd_compat = True
        frd_module.TSNE = tsne_compat
    except Exception:
        pass


def _redirect_feature_csvs(frd_module, out_dir):
    """Write frd-score's feature CSVs into the job folder, not next to the data."""
    original = frd_module.save_features_to_csv
    written = []

    def save_here(csv_file_path, *args, **kwargs):
        target = os.path.join(out_dir, os.path.basename(csv_file_path))
        written.append(target)
        return original(target, *args, **kwargs)

    frd_module.save_features_to_csv = save_here
    return written


def _common_kwargs(req):
    keys = [
        "frd_version",
        "features",
        "image_types",
        "resize_size",
        "num_workers",
        "exclude_features",
        "match_sample_count",
        "norm_ref",
    ]
    kwargs = {k: req[k] for k in keys if req.get(k) is not None}
    if isinstance(kwargs.get("resize_size"), list):
        rs = kwargs["resize_size"]
        kwargs["resize_size"] = rs[0] if len(rs) == 1 else tuple(rs)
    return kwargs


def _feature_parts(name):
    """Split a PyRadiomics feature name into (filter, class, feature)."""
    if name.startswith("diagnostics_"):
        return "diagnostics", "diagnostics", name[len("diagnostics_"):]
    parts = name.split("_")
    if len(parts) >= 3:
        return parts[0], parts[1], "_".join(parts[2:])
    if len(parts) == 2:
        return "original", parts[0], parts[1]
    return "original", "", name


def _interpretation(features_ref, features_cmp, names, top_k=20):
    """Per-feature differences between two feature sets, as standardised effect sizes.

    effect_size = (mean_comparison - mean_reference) / SD of both sets pooled.
    Unlike shifts in reference-set SDs, this stays meaningful for features that are
    nearly constant in the reference, and it does not depend on how each feature was
    rescaled. Rankings and "features for half of the change" use |effect_size|.
    """
    import numpy as np

    a = np.asarray(features_ref, dtype=float)
    b = np.asarray(features_cmp, dtype=float)
    mean_a, mean_b = np.nanmean(a, axis=0), np.nanmean(b, axis=0)
    delta = mean_b - mean_a
    pooled = np.nanstd(np.concatenate([a, b], axis=0), axis=0)
    sd_a = np.nanstd(a, axis=0)
    valid = np.isfinite(delta) & np.isfinite(pooled) & (pooled > 0)
    eff = np.zeros_like(delta)
    eff[valid] = delta[valid] / pooled[valid]
    absd = np.abs(eff)
    order = [i for i in np.argsort(-absd) if valid[i]]
    total = float(absd[valid].sum())
    cum = np.cumsum(absd[order]) / total if total > 0 else np.zeros(len(order))
    n50 = int(np.searchsorted(cum, 0.5) + 1) if total > 0 else 0
    top = []
    for i in order[:top_k]:
        filt, cls, feat = _feature_parts(names[i])
        entry = {
            "feature": names[i],
            "filter": filt,
            "class": cls,
            "effect_size": round(float(eff[i]), 3),
            "comparison_is": "higher" if delta[i] > 0 else "lower",
        }
        if sd_a[i] > 1e-12 * max(1.0, abs(mean_a[i])):
            entry["shift_in_reference_sd"] = round(float(delta[i] / sd_a[i]), 3)
        top.append(entry)
    by_class, by_filter = {}, {}
    for i in np.where(valid)[0]:
        filt, cls, _ = _feature_parts(names[i])
        by_class[cls] = by_class.get(cls, 0.0) + float(absd[i])
        filt = filt.split("-")[0]
        by_filter[filt] = by_filter.get(filt, 0.0) + float(absd[i])

    def _share(d):
        return {k: round(v / total, 3) for k, v in sorted(d.items(), key=lambda kv: -kv[1])} if total else {}

    share = _share(by_class)
    return {
        "top_changed_features": top,
        "effect_size_definition": "(comparison mean - reference mean) / SD of both sets pooled; |effect_size| near 2 means the sets barely overlap on that feature",
        "n_features": int(valid.sum()),
        "features_for_half_of_total_change": n50,
        "share_of_change_by_feature_class": share,
        "share_of_change_by_filter": _share(by_filter),
    }


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------


def _load_npz(path):
    import numpy as np

    with np.load(path) as f:
        return f["mu"][:], f["sigma"][:]


def _npz_compute(req):
    """Compare two .npz files, dropping features that are NaN/Inf in either.

    frd-score's v1 pipeline drops NaN/Inf feature columns (e.g. features that are
    constant across a dataset) when both datasets are extracted together, but
    save_frd_stats() stores a single dataset, so those columns stay NaN in the
    .npz and scipy's sqrtm can hang on them. Dropping the same columns here
    mirrors what frd-score does for two folders. Returns None if nothing needs
    dropping (then frd-score computes the value itself).
    """
    import numpy as np

    frd_module = _frd()
    mu1, s1 = _load_npz(req["paths"][0])
    mu2, s2 = _load_npz(req["paths"][1])
    if mu1.shape != mu2.shape:
        raise ValueError(
            f"The two .npz files have different feature counts ({mu1.shape[0]} vs {mu2.shape[0]}); "
            "they were made with different settings or frd-score versions."
        )
    bad = ~np.isfinite(mu1) | ~np.isfinite(mu2)
    bad |= ~np.isfinite(np.diag(s1)) | ~np.isfinite(np.diag(s2))
    if not bad.any():
        return None
    keep = ~bad
    if not keep.any():
        raise ValueError("Every feature in the .npz statistics is NaN/Inf; recompute from the image folders.")
    if not (np.isfinite(s1[np.ix_(keep, keep)]).all() and np.isfinite(s2[np.ix_(keep, keep)]).all()):
        raise ValueError("The .npz covariance has NaN/Inf values among valid features; recompute from the image folders.")
    d2 = frd_module.calculate_frechet_distance(
        mu1[keep], s1[np.ix_(keep, keep)], mu2[keep], s2[np.ix_(keep, keep)],
        means_only=bool(req.get("means_only")),
    )
    version = req.get("frd_version", "v1")
    if version == "v1":
        if req.get("use_paper_log"):
            value = float(np.log(np.sqrt(d2))) if d2 > 0 else float("-inf")
        else:
            value = float(np.log(d2)) if d2 > 0 else float("-inf")
    else:
        value = float(d2)
    return {
        "frd": value,
        "dropped_features": int(bad.sum()),
        "features_used": int(keep.sum()),
        "note": (
            f"Dropped {int(bad.sum())} features that were NaN/Inf in the saved statistics "
            "(constant across a dataset), as frd-score does when comparing two folders."
        ),
    }


def job_compute(req):
    frd_module = _frd()
    TRACKER.set_stage("loading frd-score")
    if all(str(p).endswith(".npz") for p in req["paths"]):
        TRACKER.set_stage("computing FRD from saved statistics")
        manual = _npz_compute(req)
        if manual is not None:
            return manual

    _quiet_radiomics(frd_module)
    _install_pool_tracking(frd_module)
    _patch_tsne_compat(frd_module)
    _seed(req)
    csvs = _redirect_feature_csvs(frd_module, req["out_dir"])
    TRACKER.set_plan(req.get("labels", ["reference set", "comparison set"]), req.get("total_images", 0))

    captured = {}
    original_interpret = frd_module.interpret_frd

    def interpret_capture(feature_list, feature_names, *args, **kwargs):
        captured["features"] = feature_list
        captured["names"] = list(feature_names)
        TRACKER.set_stage("interpretation: ranking features and drawing plots")
        return original_interpret(feature_list, feature_names, *args, **kwargs)

    frd_module.interpret_frd = interpret_capture

    original_stats = frd_module.calculate_feature_statistics

    def stats_capture(*args, **kwargs):
        out = original_stats(*args, **kwargs)
        try:
            captured["n_used"] = [int(x.shape[0]) for x in out[2]]
            captured["n_features"] = int(out[2][0].shape[1]) if out[2] else None
        except Exception:
            pass
        TRACKER.set_stage("computing the Fréchet distance")
        return out

    frd_module.calculate_feature_statistics = stats_capture

    kwargs = _common_kwargs(req)
    for key in ["means_only", "use_paper_log", "save_features"]:
        if req.get(key):
            kwargs[key] = True
    if req.get("paths_masks"):
        kwargs["paths_masks"] = req["paths_masks"]
    if req.get("interpret"):
        kwargs["interpret"] = True
        kwargs["interpret_dir"] = req["interpret_dir"]

    value = frd_module.compute_frd(list(req["paths"]), **kwargs)
    result = {"frd": float(value)}
    version = req.get("frd_version", "v1")
    if TRACKER.batches:
        result["sets"] = [_batch_report(b, version, req.get("exclude_features")) for b in TRACKER.batches]
    if captured.get("n_used"):
        result["n_used_after_matching"] = captured["n_used"]
    if captured.get("n_features"):
        result["n_features"] = captured["n_features"]
    if req.get("interpret") and "features" in captured:
        interp = _interpretation(captured["features"][0], captured["features"][1], captured["names"])
        interp["plots"] = sorted(str(p) for p in pathlib.Path(req["interpret_dir"]).glob("*.png"))
        result["interpretation"] = interp
    if csvs:
        result["feature_csvs"] = csvs
    return result


def job_save_stats(req):
    frd_module = _frd()
    _quiet_radiomics(frd_module)
    _install_pool_tracking(frd_module)
    csvs = _redirect_feature_csvs(frd_module, req["out_dir"])
    TRACKER.set_plan(["image set"], req.get("total_images", 0))
    kwargs = _common_kwargs(req)
    if req.get("save_features"):
        kwargs["save_features"] = True
    if req.get("paths_masks"):
        kwargs["paths_masks"] = req["paths_masks"]
    frd_module.save_frd_stats(list(req["paths"]), **kwargs)
    out = req["paths"][1]
    result = {"npz": out, "exists": os.path.isfile(out)}
    if TRACKER.batches:
        result["set"] = _batch_report(TRACKER.batches[0], req.get("frd_version", "v1"), req.get("exclude_features"))
    if result["exists"]:
        import numpy as np

        mu, _ = _load_npz(out)
        result["n_features"] = int(mu.shape[0])
        n_bad = int((~np.isfinite(mu)).sum())
        if n_bad:
            result["non_finite_features"] = n_bad
    if csvs:
        result["feature_csvs"] = csvs
    return result


def _extractor(frd_module, req, first_file):
    version = req.get("frd_version", "v1")
    norm_type, norm_range, features, image_types, norm_ref = frd_module._resolve_defaults(
        version, None, None, req.get("features"), req.get("image_types"), norm_ref=None
    )
    image_dim = 2
    if version == "v1":
        image_dim = frd_module._detect_image_dimensionality([first_file])
    extractor = frd_module.get_feature_extractor(
        frd_version=version,
        features=features,
        image_dim=image_dim,
        image_types=image_types,
    )
    return extractor, norm_type, norm_range, norm_ref


def _raw_features(frd_module, extractor, files, masks, req):
    """Raw (un-normalised) features for one file list, plus the files used."""
    import numpy as np

    kw = _common_kwargs(req)
    feats, dicts, _ = frd_module.compute_features(
        files=files,
        feature_extractor=extractor,
        masks=masks,
        resize_size=kw.get("resize_size"),
        num_workers=kw.get("num_workers"),
        frd_version=req.get("frd_version", "v1"),
    )
    batch = TRACKER.batches[-1]
    used = [f for f, ok in zip(batch["files"], batch["ok"]) if ok]
    names = list(dicts[0].keys())
    feats = np.asarray(feats, dtype=float)
    if req.get("exclude_features"):
        (feats,), names = frd_module._apply_exclude_features([feats], names, req["exclude_features"])
    finite_rows = np.isfinite(feats).all(axis=1)
    if not finite_rows.all():
        feats = feats[finite_rows]
        used = [u for u, k in zip(used, finite_rows) if k]
    return feats, names, used


def _zscore(base, *arrays):
    """z-score with the statistics of `base`; drop columns that are constant or non-finite."""
    import numpy as np

    mean = base.mean(axis=0)
    std = base.std(axis=0)
    keep = np.isfinite(mean) & np.isfinite(std) & (std > 0)
    out = [(a[:, keep] - mean[keep]) / std[keep] for a in arrays]
    finite = np.ones(int(keep.sum()), dtype=bool)
    for a in out:
        finite &= np.isfinite(a).all(axis=0)
    return [a[:, finite] for a in out], keep, finite


def job_ood(req):
    """Image- or dataset-level OOD detection with correct file-name alignment."""
    import numpy as np

    frd_module = _frd()
    _quiet_radiomics(frd_module)
    _install_pool_tracking(frd_module)
    TRACKER.set_plan(["reference (in-domain) set", "test set"], req.get("total_images", 0))
    version = req.get("frd_version", "v1")

    ref_files = list_images(req["paths"][0])
    test_files = list_images(req["paths"][1])
    masks = req.get("paths_masks") or [None, None]
    mask_lists = [list_images(m) if m else None for m in masks]
    extractor, norm_type, norm_range, norm_ref = _extractor(frd_module, req, ref_files[0])
    kw = _common_kwargs(req)
    _, _, normalized, names = frd_module.calculate_feature_statistics(
        file_lists=[ref_files, test_files],
        norm_type=norm_type,
        norm_range=norm_range,
        feature_extractor=extractor,
        mask_lists=mask_lists,
        resize_size=kw.get("resize_size"),
        norm_ref=norm_ref,
        num_workers=kw.get("num_workers"),
        exclude_features=req.get("exclude_features"),
        frd_version=version,
    )
    test_used = _used_files(TRACKER.batches[1], version, req.get("exclude_features"))
    if len(test_used) != normalized[1].shape[0]:
        raise RuntimeError(
            "Could not match OOD scores to test file names "
            f"({len(test_used)} names for {normalized[1].shape[0]} feature rows)."
        )
    TRACKER.set_stage("scoring images")
    detection_type = req.get("detection_type", "image")
    out_dir = req["out_dir"]
    results = frd_module.detect_ood(
        normalized,
        detection_type=detection_type,
        val_frac=req.get("val_frac", 0.1),
        use_val_set=bool(req.get("use_val_set")),
        id_dist_assumption=req.get("id_dist_assumption", "gaussian"),
        output_dir=out_dir,
        seed=req.get("seed"),
        filenames=[os.path.basename(f) for f in test_used],
    )
    report = {
        "detection_type": detection_type,
        "sets": [_batch_report(b, version, req.get("exclude_features")) for b in TRACKER.batches],
    }
    n_ref = normalized[0].shape[0]
    if detection_type == "dataset":
        report["nfrd"] = float(results["nfrd"])
        return report

    scores = np.asarray(results["scores"], dtype=float)
    pvals = np.asarray(results["p_values"], dtype=float)
    preds = np.asarray(results["predictions"], dtype=bool)
    names_used = [os.path.basename(f) for f in test_used]
    order = np.argsort(-scores)
    k = int(req.get("top_k", 10))

    def row(i):
        return {"file": names_used[i], "ood_score": round(float(scores[i]), 4), "p_value": round(float(pvals[i]), 5), "flagged": bool(preds[i])}

    ref_mean = normalized[0].mean(axis=0)
    ref_scores = np.linalg.norm(normalized[0] - ref_mean, axis=1)
    report.update(
        {
            "threshold": float(results["threshold"]),
            "threshold_rule": req.get("id_dist_assumption", "gaussian")
            + (" on a held-out part of the reference set" if req.get("use_val_set") else " on the reference set's own scores"),
            "n_test": int(len(scores)),
            "n_flagged": int(preds.sum()),
            "fraction_flagged": round(float(preds.mean()), 4) if len(preds) else 0.0,
            "test_score_quantiles": {q: round(float(np.quantile(scores, v)), 4) for q, v in (("p05", 0.05), ("median", 0.5), ("p95", 0.95))},
            "reference_score_quantiles": {q: round(float(np.quantile(ref_scores, v)), 4) for q, v in (("p05", 0.05), ("median", 0.5), ("p95", 0.95))},
            "most_out_of_domain": [row(i) for i in order[:k]],
            "least_out_of_domain": [row(i) for i in order[::-1][:k]],
            "csv": os.path.join(out_dir, "ood_predictions.csv"),
            "n_reference_used": int(n_ref),
        }
    )
    if not req.get("use_val_set") and n_ref < 50:
        report["small_reference_note"] = (
            f"Only {n_ref} reference images: reference scores are measured in-sample, which makes "
            "the threshold slightly strict. Prefer 50+ reference images; with more, use use_val_set=true."
        )
    return report


def job_nearest_reference(req):
    """Assign each test image to the closest of several labelled reference sets (FRD paper, Eq. 6)."""
    import numpy as np

    frd_module = _frd()
    _quiet_radiomics(frd_module)
    _install_pool_tracking(frd_module)
    refs = req["references"]  # [[label, folder], ...]
    labels = [lab for lab, _ in refs]
    TRACKER.set_plan([f"reference '{lab}'" for lab in labels] + ["test set"], req.get("total_images", 0))
    version = req.get("frd_version", "v1")
    test_files = list_images(req["test_path"])
    first = list_images(refs[0][1])[0]
    extractor, *_ = _extractor(frd_module, req, first)

    ref_feats = []
    names = None
    sets = []
    for lab, folder in refs:
        f, names, used = _raw_features(frd_module, extractor, list_images(folder), None, req)
        ref_feats.append(f)
        sets.append({"label": lab, **_batch_report(TRACKER.batches[-1], version), "images_used": len(used)})
    test_f, _, test_used = _raw_features(frd_module, extractor, test_files, None, req)
    sets.append({"label": "test", **_batch_report(TRACKER.batches[-1], version), "images_used": len(test_used)})

    TRACKER.set_stage("normalising and scoring")
    pooled = np.concatenate(ref_feats, axis=0)
    normed, _, _ = _zscore(pooled, *ref_feats, test_f)
    ref_norm, test_norm = normed[:-1], normed[-1]
    means = [r.mean(axis=0) for r in ref_norm]
    dist = np.stack([np.linalg.norm(test_norm - m, axis=1) for m in means], axis=1)
    assign = dist.argmin(axis=1)
    sorted_d = np.sort(dist, axis=1)
    margin = sorted_d[:, 1] - sorted_d[:, 0] if dist.shape[1] > 1 else np.zeros(len(dist))

    csv_path = os.path.join(req["out_dir"], "nearest_reference.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["filename", "assigned"] + [f"distance_to_{lab}" for lab in labels] + ["margin"])
        for i, f in enumerate(test_used):
            w.writerow([os.path.basename(f), labels[assign[i]]] + [round(float(x), 6) for x in dist[i]] + [round(float(margin[i]), 6)])
    counts = {lab: int((assign == j).sum()) for j, lab in enumerate(labels)}
    order = np.argsort(margin)
    return {
        "references": labels,
        "n_test": int(len(test_used)),
        "assigned_counts": counts,
        "least_certain": [
            {"file": os.path.basename(test_used[i]), "assigned": labels[assign[i]], "margin": round(float(margin[i]), 4)}
            for i in order[: int(req.get("top_k", 10))]
        ],
        "csv": csv_path,
        "n_features": int(test_norm.shape[1]),
        "sets": sets,
        "method": (
            "Radiomic features z-scored with the pooled reference sets; each test image is assigned to "
            "the reference whose mean feature vector is nearest (L2), as in Konz et al. 2026, Eq. 6. "
            "margin = distance to the second-nearest minus distance to the nearest reference."
        ),
    }


def job_compare_pairs(req):
    """Per-image and per-feature changes between paired source and output images (FRD paper, Sec. 6)."""
    import numpy as np

    frd_module = _frd()
    _quiet_radiomics(frd_module)
    _install_pool_tracking(frd_module)
    src_all = {(_stem(f)): f for f in list_images(req["source_path"])}
    out_all = {(_stem(f)): f for f in list_images(req["output_path"])}
    common = sorted(set(src_all) & set(out_all))
    if not common:
        raise ValueError("No file names in common between source_path and output_path; pairs are matched by file name (without extension).")
    unmatched = {"source_only": len(set(src_all) - set(out_all)), "output_only": len(set(out_all) - set(src_all))}
    TRACKER.set_plan(["source images", "output images"], 2 * len(common))
    extractor, *_ = _extractor(frd_module, req, src_all[common[0]])
    src_f, names, src_used = _raw_features(frd_module, extractor, [src_all[s] for s in common], None, req)
    out_f, _, out_used = _raw_features(frd_module, extractor, [out_all[s] for s in common], None, req)
    # Keep pairs where both sides produced features
    src_idx = {_stem(f): i for i, f in enumerate(src_used)}
    out_idx = {_stem(f): i for i, f in enumerate(out_used)}
    both = [s for s in common if s in src_idx and s in out_idx]
    a = src_f[[src_idx[s] for s in both]]
    b = out_f[[out_idx[s] for s in both]]
    TRACKER.set_stage("comparing pairs")
    pooled = np.concatenate([a, b], axis=0)
    sd = pooled.std(axis=0)
    keep = np.isfinite(sd) & (sd > 0) & np.isfinite(a).all(axis=0) & np.isfinite(b).all(axis=0)
    a, b = a[:, keep], b[:, keep]
    kept_names = [n for n, k in zip(names, keep) if k]
    delta = (b - a) / sd[keep]  # per-pair change in pooled-SD units
    per_image = np.linalg.norm(delta, axis=1) / np.sqrt(delta.shape[1])  # RMS change per feature
    order = np.argsort(-per_image)
    k = int(req.get("top_k", 10))
    interp = _interpretation(a, b, kept_names)
    csv_path = os.path.join(req["out_dir"], "pair_changes.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "rms_feature_change_pooled_sd"])
        for i in order:
            w.writerow([both[i], round(float(per_image[i]), 6)])
    feat_csv = os.path.join(req["out_dir"], "feature_changes.csv")
    mean_delta = delta.mean(axis=0)
    with open(feat_csv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["feature", "mean_change_pooled_sd", "mean_abs_change_pooled_sd"])
        for j in np.argsort(-np.abs(mean_delta)):
            w.writerow([kept_names[j], round(float(mean_delta[j]), 6), round(float(np.abs(delta[:, j]).mean()), 6)])
    return {
        "n_pairs": len(both),
        "unmatched": unmatched,
        "pairs_without_features": len(common) - len(both),
        "most_changed": [{"pair": both[i], "rms_feature_change": round(float(per_image[i]), 4)} for i in order[:k]],
        "least_changed": [{"pair": both[i], "rms_feature_change": round(float(per_image[i]), 4)} for i in order[::-1][:k]],
        "per_image_change_quantiles": {q: round(float(np.quantile(per_image, v)), 4) for q, v in (("p05", 0.05), ("median", 0.5), ("p95", 0.95))},
        "interpretation": interp,
        "csv_pairs": csv_path,
        "csv_features": feat_csv,
        "method": (
            "Radiomic features of each source image and its output, scaled by each feature's SD over "
            "both sets pooled. Per-image change = root-mean-square feature change; per-feature change = "
            "standardised effect size (Konz et al. 2026, Sec. 6, with pooled scaling for stability)."
        ),
    }


JOBS = {
    "env": lambda req: environment_report(),
    "inspect": job_inspect,
    "compute": job_compute,
    "save_stats": job_save_stats,
    "ood": job_ood,
    "nearest_reference": job_nearest_reference,
    "compare_pairs": job_compare_pairs,
}


def _explain(exc, log_text):
    """Turn common failures into an actionable message."""
    msg = f"{type(exc).__name__}: {exc}"
    m = re.search(r"Error extracting features for image (\S+)", log_text or "")
    if m:
        msg += f" (while reading {m.group(1)}; check that this file opens and is a valid image)"
    return msg


def main():
    request_path, result_path = sys.argv[1], sys.argv[2]
    with open(request_path, encoding="utf-8") as f:
        req = json.load(f)
    TRACKER.path = req.get("progress_path")
    started = time.time()
    payload = {"ok": False}
    caught = []
    buffer = io.StringIO()

    class Tee(io.TextIOBase):
        def write(self, s):
            buffer.write(s)
            try:
                sys.__stdout__.write(s)
            except Exception:
                pass
            return len(s)

        def flush(self):
            try:
                sys.__stdout__.flush()
            except Exception:
                pass

    try:
        if req.get("out_dir"):
            os.makedirs(req["out_dir"], exist_ok=True)
            os.chdir(req["out_dir"])
        with warnings.catch_warnings(record=True) as warns, contextlib.redirect_stdout(Tee()):
            warnings.simplefilter("always")
            payload["result"] = JOBS[req["job"]](req)
            caught = [str(w.message) for w in warns]
        payload["ok"] = True
    except BaseException as exc:  # report every failure to the server
        payload["error"] = _explain(exc, buffer.getvalue())
        payload["traceback"] = traceback.format_exc(limit=6)
    payload["library_warnings"] = sorted(set(caught))[:10]
    payload["runtime_seconds"] = round(time.time() - started, 2)
    payload["frd_score_version"] = _version_of("frd_score")
    TRACKER.set_stage("finished" if payload["ok"] else "failed")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, default=str)


if __name__ == "__main__":
    # Required for multiprocessing on macOS and Windows (spawn start method).
    main()
