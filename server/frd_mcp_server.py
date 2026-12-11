"""Local MCP server for the Fréchet Radiomic Distance (FRD).

Speaks the Model Context Protocol over stdio (newline-delimited JSON-RPC 2.0)
using only the Python standard library, so the server itself needs nothing
installed. FRD work runs in a separate worker process (frd_worker.py) started
with a Python interpreter that has frd-score and pyradiomics.

Long-running work: feature extraction can take minutes, longer than many MCP
clients wait for one tool call. Every heavy tool therefore starts a background
job and waits up to `wait_seconds` (default 45) for it. If the job is done by
then, the result comes back directly; otherwise the call returns a job_id and
Claude follows up with frd_job_status. While a call waits, the server sends
MCP progress notifications when the client asked for them.

Which interpreter runs the worker, in order:
  1. FRD_PYTHON (environment variable, or the plugin's "frd_python" setting)
  2. the recommended environment at ~/.frd-score/venv
  3. a conda environment named "frd" in a common conda location
  4. the Python running this server, then python3 / python on PATH
The first one that can import frd_score and radiomics is used.

Privacy: images are read from the user's own disk by the worker. Nothing is
uploaded or sent anywhere; the server makes no network requests.
"""

import base64
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

SERVER_NAME = "frd-score"
SERVER_VERSION = "1.2.0"
TESTED_FRD_SCORE = "1.0.1"
PYRADIOMICS_REF = "8ed5793"  # commit pinned by frd-score's own requirements
SUPPORTED_PROTOCOLS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
DEFAULT_WAIT = 45
MAX_WAIT = 600
DEFAULT_TIMEOUT = 3 * 3600
MAX_PLOT_BYTES = 1_500_000

HERE = pathlib.Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
WORKER = HERE / "frd_worker.py"
HOME = pathlib.Path.home()
RECOMMENDED_VENV = HOME / ".frd-score" / "venv"

CITATION = (
    "Konz N., Osuala R., et al. Fréchet Radiomic Distance (FRD): A Versatile "
    "Metric for Comparing Medical Imaging Datasets. Medical Image Analysis 110 "
    "(2026) 103943. doi:10.1016/j.media.2026.103943"
)

_write_lock = threading.Lock()
_env_lock = threading.Lock()
_env_cache = {"python": None, "report": None, "checked_at": 0.0, "failed_at": 0.0, "tried": []}


def log(msg):
    try:
        sys.stderr.write(f"[frd-mcp] {msg}\n")
        sys.stderr.flush()
    except Exception:
        pass


def send(message):
    data = json.dumps(message, ensure_ascii=False, default=str)
    with _write_lock:
        sys.stdout.write(data + "\n")
        sys.stdout.flush()


def _setting(name):
    """An environment setting, ignoring empty or unsubstituted ${...} values."""
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("${"):
        return None
    return value


# --------------------------------------------------------------------------
# Paths and output folders
# --------------------------------------------------------------------------


def _base_dir():
    """Directory that relative paths are resolved against."""
    project = _setting("CLAUDE_PROJECT_DIR")
    if project and os.path.isdir(project):
        return project
    return os.getcwd()


def _abs(path):
    if path is None:
        return None
    p = pathlib.Path(os.path.expanduser(str(path)))
    if not p.is_absolute():
        p = pathlib.Path(_base_dir()) / p
    return str(p.resolve())


def _usable_output_parent(d):
    try:
        d = pathlib.Path(d).resolve()
    except Exception:
        return False
    if not d.is_dir() or not os.access(d, os.W_OK):
        return False
    if d == pathlib.Path(d.anchor) or d == HOME.resolve():
        return False
    try:
        d.relative_to(PLUGIN_ROOT)
        return False  # never write into the plugin's own folder
    except ValueError:
        pass
    return True


def _output_base(explicit):
    if explicit:
        return _abs(explicit)
    configured = _setting("FRD_OUTPUT_DIR")
    if configured:
        return _abs(configured)
    for candidate in (_setting("CLAUDE_PROJECT_DIR"), os.getcwd()):
        if candidate and _usable_output_parent(candidate):
            return os.path.join(str(pathlib.Path(candidate).resolve()), "frd_outputs")
    return str(HOME / "frd-score-outputs")


def _run_dir(explicit, tool, job_id):
    base = _output_base(explicit)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}_{tool.replace('frd_', '')}_{job_id[:6]}"
    path = os.path.join(base, name)
    os.makedirs(path, exist_ok=True)
    return path


# --------------------------------------------------------------------------
# Worker processes
# --------------------------------------------------------------------------


def _popen(cmd, log_file):
    kwargs = dict(stdin=subprocess.DEVNULL, stdout=log_file, stderr=subprocess.STDOUT)
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True  # own process group: kill workers with it
    return subprocess.Popen(cmd, **kwargs)


def _kill_tree(proc):
    """Stop the worker and the multiprocessing children it started."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=30)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _tail(path, n=3000):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - n))
            return f.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def run_worker(python, request, timeout, on_start=None, tmp=None):
    """Run one worker job to completion. Returns (payload, log_tail)."""
    own_tmp = tmp is None
    tmp = tmp or tempfile.mkdtemp(prefix="frd-mcp-")
    try:
        req_path = os.path.join(tmp, "request.json")
        res_path = os.path.join(tmp, "result.json")
        log_path = os.path.join(tmp, "worker.log")
        with open(req_path, "w", encoding="utf-8") as f:
            json.dump(request, f)
        with open(log_path, "wb") as log_file:
            try:
                proc = _popen([python, str(WORKER), req_path, res_path], log_file)
            except OSError as exc:
                return {"ok": False, "error": f"Could not start {python}: {exc}"}, ""
            if on_start:
                on_start(proc)
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _kill_tree(proc)
                return (
                    {"ok": False, "error": f"Stopped after the {timeout}-second time limit. Use num_workers or resize_size, or split the job."},
                    _tail(log_path),
                )
        tail = _tail(log_path)
        if not os.path.exists(res_path):
            code = proc.returncode
            reason = "it was cancelled" if code is not None and code < 0 else f"exit code {code}"
            return {"ok": False, "error": f"The FRD worker stopped without a result ({reason})."}, tail
        try:
            with open(res_path, encoding="utf-8") as f:
                return json.load(f), tail
        except Exception as exc:
            return {"ok": False, "error": f"Unreadable result from the FRD worker: {exc}"}, tail
    finally:
        if own_tmp:
            shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------------
# Finding the FRD Python environment
# --------------------------------------------------------------------------


def _venv_python(venv):
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _is_macos_stub(path):
    """/usr/bin/python3 on a Mac without developer tools only opens an install dialog."""
    if sys.platform != "darwin" or os.path.realpath(path) != "/usr/bin/python3":
        return False
    return not (
        os.path.exists("/Library/Developer/CommandLineTools/usr/bin/python3")
        or os.path.isdir("/Applications/Xcode.app")
    )


def candidate_pythons():
    seen = []

    def add(p, source):
        if not p:
            return
        p = str(p)
        if p in [s[0] for s in seen] or _is_macos_stub(p):
            return
        seen.append((p, source))

    configured = _setting("FRD_PYTHON")
    if configured:
        add(os.path.expanduser(configured), "FRD_PYTHON setting")
    venv_py = _venv_python(RECOMMENDED_VENV)
    if venv_py.exists():
        add(venv_py, "~/.frd-score/venv")
    for base in ["miniforge3", "mambaforge", "miniconda3", "anaconda3", "opt/anaconda3", "opt/miniconda3"]:
        py = HOME / base / "envs" / "frd" / ("python.exe" if os.name == "nt" else "bin/python")
        if py.exists():
            add(py, f"conda environment 'frd' in ~/{base}")
    add(sys.executable, "the Python running this server")
    for name in ["python3", "python"]:
        found = shutil.which(name)
        if found:
            add(found, f"'{name}' on PATH")
    return seen


def probe_environment(force=False):
    """Find the first candidate Python with frd-score + pyradiomics (cached)."""
    with _env_lock:
        now = time.time()
        if not force:
            if _env_cache["python"] and now - _env_cache["checked_at"] < 600:
                return _env_cache["python"], _env_cache["report"], _env_cache["tried"]
            if not _env_cache["python"] and now - _env_cache["failed_at"] < 15:
                return None, None, _env_cache["tried"]
        tried = []
        for python, source in candidate_pythons():
            payload, tail = run_worker(python, {"job": "env"}, timeout=120)
            if not payload.get("ok"):
                tried.append({"python": python, "source": source, "error": payload.get("error"), "output": tail[-400:]})
                continue
            report = payload["result"]
            report["source"] = source
            tried.append({"python": python, "source": source, "ready": report["ok"], "problems": report["problems"]})
            if report["ok"]:
                _env_cache.update(python=python, report=report, checked_at=now, tried=tried)
                return python, report, tried
        _env_cache.update(python=None, report=None, failed_at=now, tried=tried)
        return None, None, tried


def install_instructions():
    git_req = f"pyradiomics @ git+https://github.com/AIM-Harvard/pyradiomics.git@{PYRADIOMICS_REF}"
    pkgs = f'"frd-score=={TESTED_FRD_SCORE}" "{git_req}" matplotlib scikit-learn'
    if os.name == "nt":
        venv = r"%USERPROFILE%\.frd-score\venv"
        pip_cmds = [
            f"py -3 -m venv {venv}",
            f"{venv}\\Scripts\\python.exe -m pip install --upgrade pip",
            f"{venv}\\Scripts\\python.exe -m pip install {pkgs}",
        ]
        note = "Building pyradiomics on Windows needs Visual Studio Build Tools ('Desktop development with C++'). The conda route avoids compiling."
    else:
        venv = "~/.frd-score/venv"
        pip_cmds = [
            f"python3 -m venv {venv}",
            f"{venv}/bin/python -m pip install --upgrade pip",
            f"{venv}/bin/python -m pip install {pkgs}",
        ]
        note = "pyradiomics compiles a small C extension: on macOS this needs the Xcode command line tools (xcode-select --install). The conda route avoids compiling."
    return {
        "recommended": {
            "description": "A dedicated virtual environment at ~/.frd-score/venv, which this server finds automatically.",
            "commands": pip_cmds,
            "note": note,
        },
        "conda_alternative": {
            "description": "A conda environment named 'frd' (prebuilt pyradiomics from conda-forge), also found automatically.",
            "commands": ["conda create -y -n frd -c conda-forge python=3.12 frd-score matplotlib scikit-learn"],
        },
        "custom_python": "Or point the plugin's 'Python for FRD' setting (FRD_PYTHON) at any Python that has frd-score and pyradiomics.",
        "after_installing": "Call frd_check_setup again; no restart is needed.",
    }


# --------------------------------------------------------------------------
# Background jobs
# --------------------------------------------------------------------------


class Job:
    def __init__(self, tool, request, finish, out_dir, timeout, total_images, job_id=None):
        self.id = job_id or uuid.uuid4().hex[:12]
        self.tool = tool
        self.request = request
        self.finish = finish  # payload result -> answer dict
        self.out_dir = out_dir
        self.timeout = timeout
        self.total_images = total_images
        self.status = "queued"
        self.created = time.time()
        self.started = None
        self.finished = None
        self.proc = None
        self.tmp = tempfile.mkdtemp(prefix="frd-job-")
        self.progress_path = os.path.join(self.tmp, "progress.json")
        self.answer = None
        self.error = None
        self.images = []
        self.done = threading.Event()
        self.cancel_requested = False

    def progress(self):
        info = {"status": self.status}
        try:
            with open(self.progress_path, encoding="utf-8") as f:
                p = json.load(f)
            info["stage"] = p.get("stage")
            if p.get("total"):
                info["images_done"] = p.get("done", 0)
                info["images_total"] = p.get("total")
        except Exception:
            info["stage"] = "waiting for an earlier job to finish" if self.status == "queued" else "starting"
        if self.started:
            info["elapsed_seconds"] = round((self.finished or time.time()) - self.started, 1)
        return info


JOBS = {}
_jobs_lock = threading.Lock()
_slots = threading.Semaphore(max(1, int(_setting("FRD_MAX_PARALLEL_JOBS") or 1)))
_waiting = {}  # MCP request id -> job id, while a tools/call waits on a job


def _run_job_thread(job, python):
    with _slots:
        if job.cancel_requested:
            job.status = "cancelled"
            job.error = "Cancelled before it started."
            job.finished = time.time()
            job.done.set()
            return
        job.status = "running"
        job.started = time.time()

        def on_start(proc):
            job.proc = proc

        request = dict(job.request, progress_path=job.progress_path, out_dir=job.out_dir)
        payload, tail = run_worker(python, request, job.timeout, on_start=on_start, tmp=job.tmp)
        job.finished = time.time()
        if job.cancel_requested:
            job.status = "cancelled"
            job.error = "Cancelled."
        elif not payload.get("ok"):
            job.status = "failed"
            job.error = {
                "error": payload.get("error", "FRD job failed."),
                "traceback": payload.get("traceback"),
                "worker_output_tail": tail[-1500:],
            }
        else:
            try:
                meta = {
                    "runtime_seconds": payload.get("runtime_seconds"),
                    "frd_score_version": payload.get("frd_score_version"),
                    "python": python,
                }
                if payload.get("library_warnings"):
                    meta["library_warnings"] = payload["library_warnings"]
                version = str(payload.get("frd_score_version") or "")
                if version and not version.startswith(TESTED_FRD_SCORE.split(".")[0] + "."):
                    meta["version_note"] = f"This plugin was tested with frd-score {TESTED_FRD_SCORE}."
                job.answer, job.images = job.finish(payload["result"], meta)
                job.status = "succeeded"
            except Exception as exc:
                job.status = "failed"
                job.error = {"error": f"Could not assemble the result: {type(exc).__name__}: {exc}"}
        shutil.rmtree(job.tmp, ignore_errors=True)
        job.done.set()


def start_job(tool, request, finish, out_dir, timeout, total_images, job_id=None):
    python, _ = _require_env()
    job = Job(tool, request, finish, out_dir, timeout, total_images, job_id)
    with _jobs_lock:
        JOBS[job.id] = job
        if len(JOBS) > 50:  # keep the 50 most recent jobs
            for old in sorted(JOBS.values(), key=lambda j: j.created)[: len(JOBS) - 50]:
                if old.done.is_set():
                    JOBS.pop(old.id, None)
    threading.Thread(target=_run_job_thread, args=(job, python), daemon=True).start()
    return job


def wait_for(job, wait_seconds, progress_token=None, request_id=None):
    """Wait for a job, sending progress notifications; return (data, images, is_error)."""
    deadline = time.time() + max(0, min(float(wait_seconds), MAX_WAIT))
    if request_id is not None:
        _waiting[request_id] = job.id
    try:
        while not job.done.wait(timeout=min(5.0, max(0.0, deadline - time.time()))):
            if time.time() >= deadline:
                break
            if progress_token is not None:
                p = job.progress()
                msg = p.get("stage") or job.status
                if p.get("images_total"):
                    msg += f" ({p.get('images_done', 0)}/{p['images_total']} images)"
                send({
                    "jsonrpc": "2.0",
                    "method": "notifications/progress",
                    "params": {"progressToken": progress_token, "progress": round(time.time() - job.created, 1), "message": msg},
                })
    finally:
        if request_id is not None:
            _waiting.pop(request_id, None)
    return job_report(job)


def job_report(job):
    if job.status == "succeeded":
        data = {"summary": job.answer.get("summary"), "status": "succeeded", "job_id": job.id}
        data.update({k: v for k, v in job.answer.items() if k != "summary"})
        return data, job.images, False
    if job.status in ("failed", "cancelled"):
        err = job.error if isinstance(job.error, dict) else {"error": job.error}
        return {"summary": f"{job.tool} {job.status}: {err.get('error')}", "status": job.status, "job_id": job.id, **err}, [], True
    p = job.progress()
    return {
        "summary": f"{job.tool} is still {job.status} (job {job.id}).",
        "status": job.status,
        "job_id": job.id,
        "progress": p,
        "output_dir": job.out_dir,
        "next_step": "Call frd_job_status with this job_id to keep waiting (each call waits up to wait_seconds). frd_cancel_job stops it.",
    }, [], False


# --------------------------------------------------------------------------
# Tool definitions
# --------------------------------------------------------------------------

_COMMON = {
    "frd_version": {
        "type": "string", "enum": ["v1", "v0"], "default": "v1",
        "description": "v1 (default; the published FRD: radiomic features of the original image and its wavelet bands, plus LoG for 3D; z-scored with the reference set, log-transformed) or v0 (about 100 features of the original image only, min-max, raw distance). Only compare values computed with the same version.",
    },
    "exclude_features": {
        "type": "array", "items": {"type": "string", "enum": ["textural", "wavelet", "firstorder", "shape"]},
        "description": "Feature categories to drop. Use ['shape'] with v0 when no masks are given (shape features are then constant). Changes the metric: report it.",
    },
    "resize_size": {
        "type": "array", "items": {"type": "integer", "minimum": 8}, "minItems": 1, "maxItems": 2,
        "description": "2D only: resize every image to [N] (N x N) or [W, H] first. Speeds up large images and harmonises sizes; texture features depend on size, so use the same value for every set you compare.",
    },
    "num_workers": {"type": "integer", "minimum": 1, "description": "CPU processes for feature extraction (default: all but two cores)."},
    "image_types": {
        "type": "array", "items": {"type": "string", "enum": ["Original", "LoG", "Wavelet"]},
        "description": "Advanced: override the PyRadiomics image filters. Changes the metric; leave unset for standard FRD.",
    },
    "features": {
        "type": "array", "items": {"type": "string"},
        "description": "Advanced: override the PyRadiomics feature classes (e.g. ['firstorder','glcm']). Leave unset for standard FRD.",
    },
    "seed": {"type": "integer", "default": 0, "description": "Random seed (sample matching, validation splits, t-SNE), for reproducible results."},
    "output_dir": {"type": "string", "description": "Folder for this run's outputs (plots, CSVs). Each run gets its own subfolder. Default: frd_outputs in the project, else ~/frd-score-outputs."},
    "wait_seconds": {"type": "number", "minimum": 0, "maximum": MAX_WAIT, "default": DEFAULT_WAIT, "description": "How long this call waits for the result before returning a job_id to follow up with frd_job_status. Keep the default unless the client is known to allow long tool calls."},
    "timeout_seconds": {"type": "integer", "minimum": 30, "maximum": 86400, "default": DEFAULT_TIMEOUT, "description": "Stop the job after this many seconds."},
}


def _props(*names, **extra):
    props = dict(extra)
    for n in names:
        props[n] = _COMMON[n]
    return props


_EXTRACT = ("frd_version", "exclude_features", "resize_size", "num_workers", "image_types", "features", "seed", "output_dir", "wait_seconds", "timeout_seconds")
_PATH_NOTE = " Use absolute paths."
_JOB_NOTE = " Long jobs: if not finished within wait_seconds, returns a job_id; then call frd_job_status."
_RW = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_RO = {"readOnlyHint": True, "openWorldHint": False}

TOOLS = [
    {
        "name": "frd_check_setup",
        "title": "Check FRD setup",
        "description": "Check that a Python environment with frd-score and pyradiomics is available and report versions; if not, return exact install commands to show the user. Call when another FRD tool reports a setup problem, or after installing.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": _RO,
    },
    {
        "name": "frd_inspect_inputs",
        "title": "Inspect image folders",
        "description": "Fast pre-flight check of image folders (or .npz files) before any FRD job: number of images frd-score will read (top level only), formats, 2D vs 3D, image sizes, colour images (converted to greyscale), raw intensity range and mean on a sample (to spot sets exported with different bit depth, windowing or normalisation), unreadable files, and whether mask folders pair up with their image folders." + _PATH_NOTE,
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}, "minItems": 1, "description": "Folders of images (PNG, JPG, TIFF, BMP or NIfTI .nii.gz), or .npz statistics files."},
                "mask_pairs": {"type": "array", "items": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}, "description": "Optional [image_folder, mask_folder] pairs to check."},
            },
            "required": ["paths"], "additionalProperties": False,
        },
        "annotations": _RO,
    },
    {
        "name": "frd_compute",
        "title": "Compute FRD between two image sets",
        "description": (
            "Compute the Fréchet Radiomic Distance between a reference set (e.g. real images, training data, "
            "target domain) and a comparison set (e.g. synthetic, translated, new-site, corrupted or suspect images). "
            "Lower = more similar; values are only meaningful relative to other values computed against the same "
            "reference with the same settings. Order matters for v1: the reference defines the normalisation. "
            "Both inputs are folders, or both are .npz files from frd_save_stats. interpret=true ranks the radiomic "
            "features that differ most (signed effect sizes) and returns t-SNE and feature-difference plots." + _PATH_NOTE + _JOB_NOTE
        ),
        "inputSchema": {
            "type": "object",
            "properties": _props(
                *_EXTRACT,
                reference_path={"type": "string", "description": "Reference folder (or .npz)."},
                comparison_path={"type": "string", "description": "Comparison folder (or .npz)."},
                reference_masks_path={"type": "string", "description": "Optional masks for the reference images (same count; paired by sorted file name). Computes region-of-interest FRD."},
                comparison_masks_path={"type": "string", "description": "Optional masks for the comparison images."},
                match_sample_count={"type": "boolean", "default": False, "description": "Randomly subsample the larger set to the size of the smaller one (uses seed)."},
                means_only={"type": "boolean", "default": False, "description": "Use only feature means (no covariance). Not comparable with standard FRD."},
                interpret={"type": "boolean", "default": False, "description": "Also rank the most-changed radiomic features and draw plots (needs matplotlib and scikit-learn)."},
                return_plots={"type": "boolean", "default": True, "description": "With interpret=true, include the plots as images in the result."},
                save_features={"type": "boolean", "default": False, "description": "Also save per-image feature CSVs in the run's output folder."},
                use_paper_log={"type": "boolean", "default": False, "description": "v1 only: report log(d_F) as in the paper's Eq. 3 instead of frd-score's default log(d_F^2) (exactly half). Not comparable with default values."},
            ),
            "required": ["reference_path", "comparison_path"], "additionalProperties": False,
        },
        "annotations": _RW,
    },
    {
        "name": "frd_save_stats",
        "title": "Save an image set's FRD statistics",
        "description": (
            "Extract radiomic features from one folder and save their mean and covariance to a .npz file, e.g. to share a "
            "dataset's statistics without sharing images. Caveat: each .npz is normalised with its own statistics, so "
            ".npz-vs-.npz FRD mainly reflects covariance differences and misses shifts in feature means (e.g. brightness); "
            "prefer frd_compute on two folders whenever both are available." + _PATH_NOTE + _JOB_NOTE
        ),
        "inputSchema": {
            "type": "object",
            "properties": _props(
                *_EXTRACT,
                image_path={"type": "string", "description": "Folder of images."},
                output_npz={"type": "string", "description": "Path of the .npz file to create. Must not exist yet."},
                masks_path={"type": "string", "description": "Optional masks for these images."},
                save_features={"type": "boolean", "default": False, "description": "Also save per-image feature CSVs in the run's output folder."},
            ),
            "required": ["image_path", "output_npz"], "additionalProperties": False,
        },
        "annotations": _RW,
    },
    {
        "name": "frd_detect_ood",
        "title": "Score images against a reference domain",
        "description": (
            "Per-image radiomic distance from a reference (in-domain) set, with a threshold, p-values and a CSV of every "
            "image's score ('image' mode); or one dataset-level score nFRD from 0 (indistinguishable) to 1 (fully separable) "
            "('dataset' mode). Use for out-of-domain detection (new scanner, site, protocol), screening a batch for "
            "corrupted or adversarially perturbed images, anomaly scoring against a healthy reference, or ranking generated "
            "images by realism. Returns the most and least out-of-domain files." + _PATH_NOTE + _JOB_NOTE
        ),
        "inputSchema": {
            "type": "object",
            "properties": _props(
                *_EXTRACT,
                reference_path={"type": "string", "description": "Folder of in-domain reference images (ideally 50+)."},
                test_path={"type": "string", "description": "Folder of images to score."},
                detection_type={"type": "string", "enum": ["image", "dataset"], "default": "image"},
                use_val_set={"type": "boolean", "default": False, "description": "Hold out val_frac of the reference set to set the threshold (recommended with 50+ reference images)."},
                val_frac={"type": "number", "minimum": 0.01, "maximum": 0.9, "default": 0.1},
                id_dist_assumption={"type": "string", "enum": ["gaussian", "t", "counting"], "default": "gaussian", "description": "Threshold rule: 'gaussian' = mean + 1.645 SD of reference scores; 'counting' = empirical 95th percentile of reference scores (the paper's Eq. 5); 't' = Student t."},
                top_k={"type": "integer", "minimum": 1, "maximum": 100, "default": 10, "description": "How many most/least out-of-domain images to list."},
                reference_masks_path={"type": "string"},
                test_masks_path={"type": "string"},
            ),
            "required": ["reference_path", "test_path"], "additionalProperties": False,
        },
        "annotations": _RW,
    },
    {
        "name": "frd_nearest_reference",
        "title": "Classify images by nearest reference set",
        "description": (
            "Assign each test image to the closest of 2-10 labelled reference sets in radiomic feature space (e.g. "
            "{'healthy': ..., 'cancer': ...}, scanners, sites, or real vs synthetic), as in the FRD paper's abnormality "
            "example (Eq. 6). Returns counts per label, the least certain images and a CSV of distances to every reference. "
            "A transparent baseline, not a validated classifier." + _PATH_NOTE + _JOB_NOTE
        ),
        "inputSchema": {
            "type": "object",
            "properties": _props(
                *_EXTRACT,
                references={"type": "object", "additionalProperties": {"type": "string"}, "minProperties": 2, "maxProperties": 10, "description": "Label -> folder of reference images."},
                test_path={"type": "string", "description": "Folder of images to classify."},
                top_k={"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
            ),
            "required": ["references", "test_path"], "additionalProperties": False,
        },
        "annotations": _RW,
    },
    {
        "name": "frd_compare_pairs",
        "title": "Explain changes between paired images",
        "description": (
            "For paired images (same file names) such as inputs and outputs of an image-to-image translation, "
            "harmonisation, denoising, reconstruction or augmentation step: which radiomic features changed most "
            "(signed standardised effect sizes), how many features account for half the change, and which images changed most "
            "and least (FRD paper, Sec. 6). Writes per-pair and per-feature CSVs." + _PATH_NOTE + _JOB_NOTE
        ),
        "inputSchema": {
            "type": "object",
            "properties": _props(
                *_EXTRACT,
                source_path={"type": "string", "description": "Folder of original/input images."},
                output_path={"type": "string", "description": "Folder of the corresponding outputs, with matching file names."},
                top_k={"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
            ),
            "required": ["source_path", "output_path"], "additionalProperties": False,
        },
        "annotations": _RW,
    },
    {
        "name": "frd_job_status",
        "title": "Wait for or check an FRD job",
        "description": "Wait up to wait_seconds for a job started by another FRD tool and return its result, or its progress if still running. Without job_id, list recent jobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "wait_seconds": _COMMON["wait_seconds"],
            },
            "additionalProperties": False,
        },
        "annotations": _RO,
    },
    {
        "name": "frd_cancel_job",
        "title": "Cancel an FRD job",
        "description": "Stop a queued or running FRD job and its worker processes.",
        "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"], "additionalProperties": False},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
]


# --------------------------------------------------------------------------
# Tool implementations
# --------------------------------------------------------------------------


class ToolError(Exception):
    def __init__(self, message, details=None):
        super().__init__(message)
        self.details = details or {}


def _require_env():
    python, report, tried = probe_environment()
    if not python:
        raise ToolError(
            "No Python environment with frd-score and pyradiomics was found. Show the user the install options "
            "below and ask before running them; then call frd_check_setup.",
            {"tried": tried, "install": install_instructions()},
        )
    return python, report


def _extraction_args(args):
    req = {}
    for key in ["frd_version", "exclude_features", "resize_size", "num_workers", "image_types", "features"]:
        if args.get(key) is not None:
            req[key] = args[key]
    req["seed"] = int(args.get("seed", 0))
    return req


def _inspect(paths, mask_pairs=None):
    """Inspect inputs with the worker (only needs PIL/SimpleITK); stdlib fallback."""
    python, _, _ = probe_environment()
    if python:
        payload, _ = run_worker(python, {"job": "inspect", "paths": paths, "mask_pairs": mask_pairs or []}, timeout=300)
        if payload.get("ok"):
            return payload["result"]["inputs"], payload["result"].get("masks", [])
    exts = ["bmp", "jpg", "jpeg", "png", "tif", "tiff", "nii.gz"]
    out = []
    for p in paths:
        info = {"path": p}
        if p.endswith(".npz"):
            info.update(kind="npz", exists=os.path.isfile(p))
        else:
            folder = pathlib.Path(p)
            info.update(kind="folder", exists=folder.is_dir())
            if folder.is_dir():
                files = set()
                for e in exts:
                    files.update(folder.glob(f"*.{e}"))
                info["n_images"] = len(files)
        out.append(info)
    return out, []


def _input_warnings(inputs, args, masks=()):
    warns = []
    folders = [i for i in inputs if i.get("kind") == "folder"]
    for i in inputs:
        name = i["path"]
        if not i.get("exists"):
            warns.append(f"Path not found: {name}")
            continue
        if i.get("kind") == "folder" and not i.get("n_images"):
            warns.append(f"No supported images at the top level of {name}. {i.get('note', '')}".strip())
        if i.get("unsupported_extensions"):
            warns.append(f"{name} contains {', '.join(i['unsupported_extensions'])} files, which frd-score does not read; convert DICOM/other formats to PNG or NIfTI (.nii.gz).")
        exts = i.get("extensions") or {}
        if len([e for e in exts if e != "nii.gz"]) > 1:
            warns.append(f"{name} mixes formats ({', '.join(exts)}); keep one format per folder.")
        if i.get("sizes_vary"):
            warns.append(f"Image sizes vary within {name}; texture features depend on size, so consider resize_size (2D).")
        if i.get("colour"):
            warns.append(f"{name} has colour images: frd-score converts them to greyscale luminance, so pure colour differences are invisible to FRD.")
        if i.get("multi_frame"):
            warns.append(f"{name} has multi-frame images; only the first frame is read.")
        if i.get("unreadable_examples"):
            warns.append(f"Some files in {name} could not be read, e.g. {i['unreadable_examples'][0].get('file')}.")
    dims = set()
    for i in folders:
        d = i.get("dims")
        if isinstance(d, list):
            dims.update(d)
        elif d:
            dims.add(d)
    if len(dims) > 1:
        warns.append("The inputs mix 2D and 3D images; FRD can only compare sets of the same dimensionality.")
    stats = [(i["path"], i["intensity"]) for i in folders if i.get("intensity")]
    if len(stats) >= 2:
        (name_a, a) = stats[0]
        for name_b, b in stats[1:]:
            range_a, range_b = a["max"] - a["min"], b["max"] - b["min"]
            widest = max(range_a, range_b)
            if widest <= 0:
                continue
            if min(range_a, range_b) * 1.5 < widest or abs(a["mean"] - b["mean"]) > 0.25 * widest:
                warns.append(
                    f"Raw intensities differ between {name_a} (range {a['min']:g} to {a['max']:g}, mean {a['mean']:g}) and "
                    f"{name_b} (range {b['min']:g} to {b['max']:g}, mean {b['mean']:g}), on a sample of files. FRD responds to "
                    "bit depth, windowing and normalisation, so if this comes from how the images were exported, prepare both sets "
                    "the same way first; a plain brightness change can move FRD more than a real texture difference."
                )
    counts = [i.get("n_images") for i in folders if i.get("n_images")]
    if len(counts) == 2 and max(counts) >= 2 * min(counts) and not args.get("match_sample_count"):
        warns.append(f"The sets differ a lot in size ({counts[0]} vs {counts[1]}); consider match_sample_count=true.")
    if counts and min(counts) < 10:
        warns.append("Fewer than 10 images in a set: the FRD paper found FRD stable down to about N=10; below that, treat values as rough.")
    if args.get("frd_version") == "v0" and not args.get("reference_masks_path") and "shape" not in (args.get("exclude_features") or []):
        warns.append("v0 without masks: shape features are constant; consider exclude_features=['shape'].")
    for m in masks:
        if m.get("warning"):
            warns.append(m["warning"])
    return warns


def _check_inputs(paths, args, mask_pairs=None, require_images=True):
    inputs, masks = _inspect(paths, mask_pairs)
    warns = _input_warnings(inputs, args, masks)
    errors = [m["error"] for m in masks if m.get("error")]
    if require_images:
        for i in inputs:
            if not i.get("exists"):
                errors.append(f"Path not found: {i['path']}")
            elif i.get("kind") == "folder" and not i.get("n_images"):
                errors.append(f"No readable images at the top level of {i['path']}. {i.get('note', '')}".strip())
    if errors:
        raise ToolError(" ".join(errors), {"inputs": inputs, "warnings": warns})
    for i in inputs:
        i.pop("sample_checked", None)
    return inputs, warns


def _short(info):
    return {k: v for k, v in info.items() if k in ("path", "kind", "n_images", "dims", "extensions", "sizes_seen", "colour", "intensity")}


def _plot_images(paths):
    images = []
    for p in paths:
        try:
            if os.path.getsize(p) <= MAX_PLOT_BYTES:
                with open(p, "rb") as f:
                    images.append({"type": "image", "data": base64.b64encode(f.read()).decode("ascii"), "mimeType": "image/png"})
        except OSError:
            pass
    return images


def tool_check_setup(args, ctx):
    python, report, tried = probe_environment(force=True)
    if python:
        out = {
            "summary": f"Ready: frd-score {report['packages'].get('frd_score')} with pyradiomics {report['packages'].get('radiomics')} in {python}.",
            "ready": True,
            "python": python,
            "found_via": report.get("source"),
            "python_version": report.get("python_version"),
            "packages": report.get("packages"),
            "default_output_folder": _output_base(None),
        }
        if report.get("optional_missing"):
            out["optional_missing"] = report["optional_missing"]
            out["optional_note"] = "matplotlib and scikit-learn are only needed for interpret=true and dataset-level OOD."
        return out
    return {
        "summary": "Not ready: no Python with frd-score and pyradiomics found. Show the user the install options and ask before running them.",
        "ready": False,
        "tried": tried,
        "install": install_instructions(),
        "server_platform": sys.platform,
    }


def tool_inspect_inputs(args, ctx):
    paths = [_abs(p) for p in args["paths"]]
    mask_pairs = [[_abs(a), _abs(b)] for a, b in (args.get("mask_pairs") or [])]
    inputs, masks = _inspect(paths, mask_pairs)
    warns = _input_warnings(inputs, {}, masks)
    for m in masks:
        if m.get("error"):
            warns.append(m["error"])
    n = ", ".join(f"{os.path.basename(i['path']) or i['path']}: {i.get('n_images', i.get('kind'))}" for i in inputs)
    return {"summary": f"Images found ({n}). {len(warns)} warning(s).", "inputs": inputs, "masks": masks, "warnings": warns}


def _scale(version, paper_log):
    if version == "v1":
        return "log(d_F)" if paper_log else "log(d_F^2), frd-score default"
    return "raw Fréchet distance (v0)"


def tool_compute(args, ctx):
    ref, comp = _abs(args["reference_path"]), _abs(args["comparison_path"])
    is_npz = [p.endswith(".npz") for p in (ref, comp)]
    if any(is_npz) and not all(is_npz):
        raise ToolError("Compare two folders or two .npz files, not a mix. Prefer two folders; if one set is only available as .npz, make the other with frd_save_stats using the same settings.")
    mask_pairs = []
    masks = None
    if args.get("reference_masks_path") or args.get("comparison_masks_path"):
        if all(is_npz):
            raise ToolError("Masks only apply when computing from image folders, not .npz files.")
        masks = [_abs(args.get("reference_masks_path")), _abs(args.get("comparison_masks_path"))]
        mask_pairs = [[img, m] for img, m in zip((ref, comp), masks) if m]
    inputs, warns = _check_inputs([ref, comp], args, mask_pairs)
    version = args.get("frd_version") or "v1"
    if all(is_npz):
        warns.append(
            "Computed from .npz files: each set was normalised with its own statistics, so this value mainly reflects "
            "covariance differences, is less sensitive to shifts in feature means, and is not comparable with folder-mode values."
        )
    request = {"job": "compute", "paths": [ref, comp], **_extraction_args(args)}
    if masks:
        request["paths_masks"] = masks
    if all(is_npz):
        request["norm_ref"] = "independent"
    for key in ["match_sample_count", "means_only", "save_features", "use_paper_log", "interpret"]:
        if args.get(key):
            request[key] = True
    if args.get("interpret"):
        request["interpret_dir"] = os.path.join(ctx["out_dir"], "interpretability")
    request["total_images"] = sum(i.get("n_images") or 0 for i in inputs)
    request["labels"] = [f"reference ({os.path.basename(ref)})", f"comparison ({os.path.basename(comp)})"]
    return_plots = args.get("return_plots", True)

    def finish(result, meta):
        value = result["frd"]
        sets = result.get("sets") or []
        n = [s.get("images_used") for s in sets] or [i.get("n_images") for i in inputs]
        answer = {
            "summary": (
                f"FRD {version} = {value:.4g} ({_scale(version, args.get('use_paper_log'))}) between reference "
                f"'{os.path.basename(ref)}' (n={n[0] if n else '?'}) and comparison '{os.path.basename(comp)}' "
                f"(n={n[1] if len(n) > 1 else '?'}). Lower = more similar; interpret relative to baselines with the same reference and settings."
            ),
            "frd": value,
            "frd_version": version,
            "scale": _scale(version, args.get("use_paper_log")),
            "reference": _short(inputs[0]),
            "comparison": _short(inputs[1]),
            "images_used": sets,
            "settings": {k: v for k, v in request.items() if k not in ("job", "paths", "total_images", "labels")},
            "warnings": list(warns),
            "output_dir": ctx["out_dir"],
            "citation": CITATION,
            **meta,
        }
        for key in ("n_features", "n_used_after_matching", "feature_csvs"):
            if key in result:
                answer[key] = result[key]
        for s in sets:
            if s.get("images_skipped") or s.get("images_dropped_nan"):
                answer["warnings"].append("Some images were not used (see images_used); report the numbers actually used.")
                break
        if result.get("dropped_features"):
            answer["dropped_features"] = result["dropped_features"]
            answer["features_used"] = result.get("features_used")
            answer["warnings"].append(result["note"])
        images = []
        if "interpretation" in result:
            answer["interpretation"] = result["interpretation"]
            if return_plots:
                images = _plot_images(result["interpretation"].get("plots", []))
        return answer, images

    return request, finish


def tool_save_stats(args, ctx):
    src, out = _abs(args["image_path"]), _abs(args["output_npz"])
    if not out.endswith(".npz"):
        raise ToolError("output_npz must end with .npz.")
    if os.path.exists(out):
        raise ToolError(f"{out} already exists. Choose a new file name.")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    mask_pairs = [[src, _abs(args["masks_path"])]] if args.get("masks_path") else []
    inputs, warns = _check_inputs([src], args, mask_pairs)
    request = {"job": "save_stats", "paths": [src, out], **_extraction_args(args), "total_images": inputs[0].get("n_images") or 0}
    if args.get("masks_path"):
        request["paths_masks"] = [_abs(args["masks_path"])]
    if args.get("save_features"):
        request["save_features"] = True

    def finish(result, meta):
        answer = {
            "summary": f"Saved FRD statistics of '{os.path.basename(src)}' to {result['npz']}.",
            "npz": result["npz"],
            "created": result["exists"],
            "n_features": result.get("n_features"),
            "images_used": result.get("set"),
            "source": _short(inputs[0]),
            "settings": {k: v for k, v in request.items() if k not in ("job", "paths", "total_images")},
            "warnings": warns + ["Compare .npz files only with other .npz files made with the same settings and frd-score version."],
            "output_dir": ctx["out_dir"],
            **meta,
        }
        if result.get("non_finite_features"):
            answer["non_finite_features"] = result["non_finite_features"]
            answer["warnings"].append("Some features are constant within this set and stored as NaN; frd_compute drops them when comparing .npz files.")
        if result.get("feature_csvs"):
            answer["feature_csvs"] = result["feature_csvs"]
        return answer, []

    return request, finish


def tool_detect_ood(args, ctx):
    ref, test = _abs(args["reference_path"]), _abs(args["test_path"])
    masks = None
    mask_pairs = []
    if args.get("reference_masks_path") or args.get("test_masks_path"):
        masks = [_abs(args.get("reference_masks_path")), _abs(args.get("test_masks_path"))]
        mask_pairs = [[img, m] for img, m in zip((ref, test), masks) if m]
    inputs, warns = _check_inputs([ref, test], dict(args, match_sample_count=True), mask_pairs)
    detection = args.get("detection_type", "image")
    request = {
        "job": "ood", "paths": [ref, test], "detection_type": detection, **_extraction_args(args),
        "total_images": sum(i.get("n_images") or 0 for i in inputs), "top_k": int(args.get("top_k", 10)),
    }
    for key in ["use_val_set", "val_frac", "id_dist_assumption"]:
        if args.get(key) is not None:
            request[key] = args[key]
    if masks:
        request["paths_masks"] = masks

    def finish(result, meta):
        if detection == "dataset":
            summary = f"nFRD = {result['nfrd']:.3f} for '{os.path.basename(test)}' vs reference '{os.path.basename(ref)}' (0 = indistinguishable, 1 = fully separable)."
        else:
            summary = (
                f"{result['n_flagged']} of {result['n_test']} images in '{os.path.basename(test)}' exceed the out-of-domain threshold "
                f"({result['threshold']:.4g}) of reference '{os.path.basename(ref)}'. About 5% of truly in-domain images are expected to exceed it by chance."
            )
        answer = {"summary": summary, **result, "reference": _short(inputs[0]), "test": _short(inputs[1]),
                  "warnings": warns, "output_dir": ctx["out_dir"], "citation": CITATION, **meta}
        if detection == "dataset":
            answer["meaning"] = "nFRD = 2*|AUC - 0.5| for separating reference from test images by their distance to the reference mean."
        return answer, []

    return request, finish


def tool_nearest_reference(args, ctx):
    refs = args.get("references") or {}
    if not isinstance(refs, dict) or len(refs) < 2:
        raise ToolError("references must map at least two labels to folders, e.g. {'healthy': '/data/healthy', 'cancer': '/data/cancer'}.")
    pairs = [[str(k), _abs(v)] for k, v in refs.items()]
    test = _abs(args["test_path"])
    inputs, warns = _check_inputs([p for _, p in pairs] + [test], {})
    request = {
        "job": "nearest_reference", "references": pairs, "test_path": test, **_extraction_args(args),
        "total_images": sum(i.get("n_images") or 0 for i in inputs), "top_k": int(args.get("top_k", 10)),
    }

    def finish(result, meta):
        counts = ", ".join(f"{k}: {v}" for k, v in result["assigned_counts"].items())
        answer = {"summary": f"Assigned {result['n_test']} test images by nearest reference ({counts}).", **result,
                  "warnings": warns, "output_dir": ctx["out_dir"], "citation": CITATION, **meta}
        return answer, []

    return request, finish


def tool_compare_pairs(args, ctx):
    src, out = _abs(args["source_path"]), _abs(args["output_path"])
    inputs, warns = _check_inputs([src, out], {})
    request = {
        "job": "compare_pairs", "source_path": src, "output_path": out, **_extraction_args(args),
        "total_images": sum(i.get("n_images") or 0 for i in inputs), "top_k": int(args.get("top_k", 10)),
    }

    def finish(result, meta):
        interp = result["interpretation"]
        top = interp["top_changed_features"][:3]
        top_txt = "; ".join(f"{t['feature']} {t['comparison_is']} (effect size {t['effect_size']:+.2f})" for t in top)
        answer = {
            "summary": (
                f"{result['n_pairs']} pairs compared. {interp['features_for_half_of_total_change']} of {interp['n_features']} "
                f"features account for half of the total change. Largest changes: {top_txt}."
            ),
            **result, "warnings": warns, "output_dir": ctx["out_dir"], "citation": CITATION, **meta,
        }
        return answer, []

    return request, finish


JOB_TOOLS = {
    "frd_compute": tool_compute,
    "frd_save_stats": tool_save_stats,
    "frd_detect_ood": tool_detect_ood,
    "frd_nearest_reference": tool_nearest_reference,
    "frd_compare_pairs": tool_compare_pairs,
}


def tool_job_status(args, ctx):
    job_id = args.get("job_id")
    if not job_id:
        with _jobs_lock:
            jobs = sorted(JOBS.values(), key=lambda j: j.created, reverse=True)[:20]
        listing = [{"job_id": j.id, "tool": j.tool, **j.progress(), "output_dir": j.out_dir} for j in jobs]
        return {"summary": f"{len(listing)} recent job(s).", "jobs": listing}, [], False
    job = JOBS.get(job_id)
    if job is None:
        raise ToolError(f"No job {job_id}. Jobs are kept in memory and are lost when the FRD server restarts.")
    return wait_for(job, args.get("wait_seconds", DEFAULT_WAIT), ctx.get("progress_token"), ctx.get("request_id"))


def tool_cancel_job(args, ctx):
    job = JOBS.get(args["job_id"])
    if job is None:
        raise ToolError(f"No job {args['job_id']}.")
    if job.done.is_set():
        return {"summary": f"Job {job.id} already {job.status}.", "job_id": job.id, "status": job.status}
    job.cancel_requested = True
    _kill_tree(job.proc)
    job.done.wait(timeout=10)
    return {"summary": f"Job {job.id} cancelled.", "job_id": job.id, "status": job.status}


SYNC_TOOLS = {
    "frd_check_setup": tool_check_setup,
    "frd_inspect_inputs": tool_inspect_inputs,
    "frd_cancel_job": tool_cancel_job,
}


# --------------------------------------------------------------------------
# JSON-RPC / MCP plumbing
# --------------------------------------------------------------------------


def _tool_result(data, is_error=False, images=()):
    summary = data.get("summary")
    body = {k: v for k, v in data.items() if k != "summary"}
    text = (summary + "\n" if summary else "") + json.dumps(body, ensure_ascii=False, default=str, separators=(",", ":"))
    return {
        "content": [{"type": "text", "text": text}, *images],
        "structuredContent": json.loads(json.dumps(data, default=str)),
        "isError": is_error,
    }


def handle_tool_call(msg):
    req_id = msg.get("id")
    params = msg.get("params") or {}
    name = params.get("name")
    args = params.get("arguments") or {}
    ctx = {"request_id": req_id, "progress_token": (params.get("_meta") or {}).get("progressToken")}
    try:
        if name in JOB_TOOLS:
            job_stub = uuid.uuid4().hex[:12]
            ctx["out_dir"] = _run_dir(args.get("output_dir"), name, job_stub)
            try:
                request, finish = JOB_TOOLS[name](args, ctx)
            except Exception:
                shutil.rmtree(ctx["out_dir"], ignore_errors=True)
                raise
            timeout = int(args.get("timeout_seconds") or DEFAULT_TIMEOUT)
            job = start_job(name, request, finish, ctx["out_dir"], timeout, request.get("total_images", 0), job_stub)
            data, images, is_error = wait_for(job, args.get("wait_seconds", DEFAULT_WAIT), ctx["progress_token"], req_id)
            result = _tool_result(data, is_error, images)
        elif name == "frd_job_status":
            data, images, is_error = tool_job_status(args, ctx)
            result = _tool_result(data, is_error, images)
        elif name in SYNC_TOOLS:
            result = _tool_result(SYNC_TOOLS[name](args, ctx))
        else:
            send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown tool: {name}"}})
            return
    except ToolError as exc:
        result = _tool_result({"summary": str(exc), "error": str(exc), **exc.details}, is_error=True)
    except KeyError as exc:
        result = _tool_result({"summary": f"Missing required argument: {exc}", "error": f"Missing required argument: {exc}"}, is_error=True)
    except Exception as exc:  # never crash the server on a bad call
        log(f"tool {name} failed: {exc!r}")
        result = _tool_result({"summary": f"{type(exc).__name__}: {exc}", "error": f"{type(exc).__name__}: {exc}"}, is_error=True)
    send({"jsonrpc": "2.0", "id": req_id, "result": result})


INSTRUCTIONS = (
    "Fréchet Radiomic Distance (FRD) tools: compare sets of medical images (real vs synthetic, sites, scanners, "
    "before/after processing) in an interpretable radiomic feature space, score individual images against a reference "
    "domain, classify images by nearest reference set, and explain changes between paired images. Images stay on this "
    "computer. Start with frd_inspect_inputs; FRD values are only meaningful relative to baselines computed against the "
    "same reference with the same settings. Heavy tools return a job_id when they need longer than wait_seconds: then "
    "call frd_job_status. If a tool reports a missing environment, call frd_check_setup and ask the user before installing."
)


def handle(msg):
    method = msg.get("method")
    req_id = msg.get("id")
    is_request = "id" in msg and method is not None

    if method == "initialize":
        requested = (msg.get("params") or {}).get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        send({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "title": "Fréchet Radiomic Distance (FRD)", "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            },
        })
    elif method == "ping":
        send({"jsonrpc": "2.0", "id": req_id, "result": {}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
    elif method == "tools/call":
        threading.Thread(target=handle_tool_call, args=(msg,), daemon=True).start()
    elif method == "notifications/cancelled":
        target = (msg.get("params") or {}).get("requestId")
        job = JOBS.get(_waiting.get(target, ""))
        if job is not None and not job.done.is_set():
            log(f"request {target} cancelled: stopping job {job.id}")
            job.cancel_requested = True
            _kill_tree(job.proc)
    elif method and method.startswith("notifications/"):
        pass  # initialized, etc.
    elif is_request:
        send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})


def _setup_stdio():
    """UTF-8 JSON lines on every platform (Windows pipes default to a legacy code page)."""
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def main():
    _setup_stdio()
    log(f"started (server {SERVER_VERSION}, python {sys.version.split()[0]})")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        for m in msg if isinstance(msg, list) else [msg]:
            try:
                handle(m)
            except Exception as exc:
                log(f"error handling message: {exc!r}")
                if isinstance(m, dict) and "id" in m:
                    send({"jsonrpc": "2.0", "id": m.get("id"), "error": {"code": -32603, "message": str(exc)}})
    for job in list(JOBS.values()):
        if not job.done.is_set():
            job.cancel_requested = True
            _kill_tree(job.proc)


if __name__ == "__main__":
    main()
