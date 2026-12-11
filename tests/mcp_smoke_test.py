"""Smoke test: drive the FRD MCP server over stdio like an MCP client would.

Usage:
    python tests/make_test_data.py /tmp/frd-test-data          # with the FRD environment's Python
    FRD_PYTHON=/path/to/frd/env/python python3 tests/mcp_smoke_test.py /tmp/frd-test-data

Only needs the standard library (the server finds the FRD environment).
"""

import csv
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = ROOT / "server" / "frd_mcp_server.py"


class Client:
    def __init__(self, env=None):
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        self.next_id = 1
        self.notifications = []

    def _write(self, obj):
        self.proc.stdin.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def request(self, method, params=None):
        msg_id = self.next_id
        self.next_id += 1
        self._write({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("server closed stdout")
            msg = json.loads(line.decode("utf-8"))
            if msg.get("id") == msg_id:
                return msg
            if "method" in msg:
                self.notifications.append(msg)

    def notify(self, method, params=None):
        self._write({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def call(self, name, arguments, meta=None):
        params = {"name": name, "arguments": arguments}
        if meta:
            params["_meta"] = meta
        msg = self.request("tools/call", params)
        result = msg["result"]
        return result["isError"], result["structuredContent"], result["content"]

    def run(self, name, arguments):
        """Call a job tool and keep waiting until it finishes."""
        err, data, content = self.call(name, arguments)
        while not err and data.get("status") in ("queued", "running"):
            err, data, content = self.call("frd_job_status", {"job_id": data["job_id"], "wait_seconds": 30})
        return err, data, content

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=20)


failed = 0


def check(cond, label):
    global failed
    print(("PASS " if cond else "FAIL ") + label, flush=True)
    if not cond:
        failed += 1


def worker_processes():
    out = subprocess.run(["pgrep", "-f", "frd_worker.py"], capture_output=True, text=True).stdout.split()
    return [p for p in out if p.strip()]


def main(data):
    project = tempfile.mkdtemp(prefix="frd-project-")
    env = dict(os.environ, CLAUDE_PROJECT_DIR=project)
    c = Client(env)
    init = c.request("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "0"}})
    check(init["result"]["protocolVersion"] == "2025-11-25", "initialize negotiates 2025-11-25")
    old = Client(env)
    check(old.request("initialize", {"protocolVersion": "2024-11-05"})["result"]["protocolVersion"] == "2024-11-05", "older protocol version accepted")
    old.close()
    c.notify("notifications/initialized")
    check(c.request("ping")["result"] == {}, "ping")
    tools = [t["name"] for t in c.request("tools/list")["result"]["tools"]]
    check(len(tools) == 9, f"tools/list returns 9 tools: {tools}")
    check("error" in c.request("resources/list"), "unknown method returns an error")

    err, setup, _ = c.call("frd_check_setup", {})
    check(not err and setup["ready"], f"setup ready via {setup.get('found_via')}")
    check(setup.get("default_output_folder", "").startswith(project), "default output folder is in CLAUDE_PROJECT_DIR")

    # --- inspection --------------------------------------------------------
    err, insp, _ = c.call("frd_inspect_inputs", {
        "paths": [f"{data}/real", f"{data}/nested", f"{data}/vol_a", f"{data}/colour", f"{data}/réel_ü"],
        "mask_pairs": [[f"{data}/real", f"{data}/real_masks_short"]],
    })
    ins = insp["inputs"]
    check(not err and ins[0]["n_images"] == 40, "inspect counts 40 PNGs")
    check(ins[1]["n_images"] == 0 and "subfolders" in ins[1].get("note", ""), "inspect notes nested images")
    check(ins[2]["dims"] == 3, "inspect detects 3D NIfTI")
    check(ins[3].get("colour") and any("greyscale" in w for w in insp["warnings"]), "inspect warns about colour images")
    check(ins[4]["n_images"] == 15, "non-ASCII folder name works")
    check(insp["masks"][0].get("error"), "inspect reports mask count mismatch")
    stats = ins[0].get("intensity") or {}
    check(stats.get("files_sampled") and stats["min"] < stats["mean"] < stats["max"], f"inspect reports raw intensity stats: {stats}")
    check(any("Raw intensities differ" in w for w in insp["warnings"]), "inspect warns when raw intensities differ between folders")
    err, insp2, _ = c.call("frd_inspect_inputs", {"paths": [os.path.join(data, "real"), os.path.join(data, "synthetic_good")]})
    check(not err and not any("Raw intensities differ" in w for w in insp2["warnings"]), "no intensity warning for similar folders")

    # --- compute ------------------------------------------------------------
    err, good, _ = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_good"})
    check(not err and good["status"] == "succeeded" and isinstance(good.get("frd"), float), f"FRD real vs good = {good.get('frd')}")
    check(good["summary"].startswith("FRD v1"), "result starts with a readable summary")
    check(good["output_dir"].startswith(os.path.join(project, "frd_outputs")), "run folder under the project")
    check(good["images_used"][0]["images_used"] == 40, "reports images used per set")
    err, bad, _ = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_bad"})
    check(not err and bad["frd"] > good["frd"], f"FRD real vs bad = {bad.get('frd')} (> good)")

    err, interp, content = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_bad", "interpret": True})
    it = interp.get("interpretation", {})
    top = it.get("top_changed_features", [])
    check(not err and len(top) == 20 and "effect_size" in top[0], f"interpretation: {len(top)} signed features, {it.get('features_for_half_of_total_change')} features for half the change {interp.get('error') or ''}")
    by_filter = it.get("share_of_change_by_filter", {})
    check(set(by_filter) <= {"original", "wavelet", "log", "diagnostics"} and abs(sum(by_filter.values()) - 1) < 0.01, f"share by filter: {by_filter}")
    check(all(abs(t["effect_size"]) <= 2.5 for t in top), f"effect sizes are bounded (max {max([abs(t['effect_size']) for t in top] or [0])})")
    check(sum(1 for x in content if x.get("type") == "image") == 2, "interpretation plots returned as images")
    check(all(p.startswith(interp["output_dir"]) for p in it.get("plots", [])), "plots written inside the run folder")

    err, masked, _ = c.run("frd_compute", {
        "reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_good",
        "reference_masks_path": f"{data}/real_masks", "comparison_masks_path": f"{data}/synthetic_good_masks",
    })
    check(not err and isinstance(masked.get("frd"), float), f"FRD with masks = {masked.get('frd')}")
    err, short, _ = c.call("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_good", "reference_masks_path": f"{data}/real_masks_short"})
    check(err and "masks for" in short["error"], "mask count mismatch is rejected before running")
    err, skip, _ = c.run("frd_compute", {
        "reference_path": f"{data}/synthetic_bad", "comparison_path": f"{data}/synthetic_good",
        "reference_masks_path": f"{data}/synthetic_bad_masks_one_empty", "comparison_masks_path": f"{data}/synthetic_good_masks",
    })
    check(not err and skip["images_used"][0].get("images_skipped") == 1, "an empty mask is reported as skipped")

    err, v0, _ = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_good", "frd_version": "v0"})
    check(not err and any("shape" in w for w in v0["warnings"]), f"v0 = {v0.get('frd')} with shape warning")
    err, vol, _ = c.run("frd_compute", {"reference_path": f"{data}/vol_a", "comparison_path": f"{data}/vol_b"})
    check(not err and isinstance(vol.get("frd"), float), f"3D FRD = {vol.get('frd')}")
    err, uni, _ = c.run("frd_compute", {"reference_path": f"{data}/réel_ü", "comparison_path": f"{data}/synthetic_good"})
    check(not err and isinstance(uni.get("frd"), float), "compute with a non-ASCII path")

    err, m1, _ = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_bad", "match_sample_count": True, "seed": 3})
    err2, m2, _ = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_bad", "match_sample_count": True, "seed": 3})
    check(not err and not err2 and m1["frd"] == m2["frd"], "match_sample_count is reproducible with a seed")

    err, feats, _ = c.run("frd_compute", {"reference_path": f"{data}/real", "comparison_path": f"{data}/synthetic_good", "save_features": True})
    csvs = feats.get("feature_csvs", [])
    check(not err and csvs and all(p.startswith(feats["output_dir"]) for p in csvs), "feature CSVs go to the run folder, not next to the data")
    check(not any(n.endswith(".csv") for n in os.listdir(data)), "nothing written into the data's parent folder")

    # --- relative paths resolve against the project ----------------------
    os.symlink(f"{data}/real", os.path.join(project, "real_link"))
    err, rel, _ = c.run("frd_compute", {"reference_path": "real_link", "comparison_path": f"{data}/synthetic_good"})
    check(not err and rel["frd"] == good["frd"], "relative path resolved against CLAUDE_PROJECT_DIR")

    # --- .npz ------------------------------------------------------------------
    npz_dir = tempfile.mkdtemp()
    a, b, bb = (os.path.join(npz_dir, n) for n in ("real.npz", "good.npz", "bad.npz"))
    ok = all(not c.run("frd_save_stats", {"image_path": f"{data}/{src}", "output_npz": out})[0]
             for src, out in (("real", a), ("synthetic_good", b), ("synthetic_bad", bb)))
    check(ok and all(os.path.exists(p) for p in (a, b, bb)), "save_stats creates three .npz files")
    err, _, _ = c.call("frd_save_stats", {"image_path": f"{data}/real", "output_npz": a})
    check(err, "save_stats refuses to overwrite")
    err, npz, _ = c.run("frd_compute", {"reference_path": a, "comparison_path": b})
    err2, npz_bad, _ = c.run("frd_compute", {"reference_path": a, "comparison_path": bb})
    check(not err and abs(npz["frd"]) != float("inf"), f".npz FRD finite = {npz.get('frd')} (dropped {npz.get('dropped_features')})")
    check(not err2 and npz_bad["frd"] > npz["frd"], ".npz ranks bad above good")
    err, mixed, _ = c.call("frd_compute", {"reference_path": a, "comparison_path": f"{data}/synthetic_good"})
    check(err and "not a mix" in mixed["error"], "mixed npz/folder rejected with guidance")

    # --- OOD ---------------------------------------------------------------
    err, ood, _ = c.run("frd_detect_ood", {"reference_path": f"{data}/real", "test_path": f"{data}/synthetic_bad"})
    check(not err and ood.get("n_test") == 25 and len(ood.get("most_out_of_domain", [])) == 10, f"image OOD flagged {ood.get('n_flagged')}/{ood.get('n_test')}")
    err, ood_in, _ = c.run("frd_detect_ood", {"reference_path": f"{data}/real", "test_path": f"{data}/synthetic_good", "id_dist_assumption": "counting"})
    check(not err and ood_in["n_flagged"] < ood["n_flagged"], f"in-domain set flagged less ({ood_in.get('n_flagged')}/{ood_in.get('n_test')})")
    err, ood_t, _ = c.run("frd_detect_ood", {"reference_path": f"{data}/real", "test_path": f"{data}/synthetic_bad", "id_dist_assumption": "t", "use_val_set": True})
    check(not err and "threshold" in ood_t, "t-threshold with validation split runs")
    err, ood_m, _ = c.run("frd_detect_ood", {
        "reference_path": f"{data}/real", "test_path": f"{data}/synthetic_bad",
        "reference_masks_path": f"{data}/real_masks", "test_masks_path": f"{data}/synthetic_bad_masks_one_empty",
    })
    with open(ood_m["csv"]) as fh:
        rows = list(csv.DictReader(fh))
    names = [r["filename"] for r in rows]
    check(not err and len(rows) == 24 and "img_003.png" not in names and names[3] == "img_004.png", "OOD CSV stays aligned when an image is skipped")
    err, ood_ds, _ = c.run("frd_detect_ood", {"reference_path": f"{data}/real", "test_path": f"{data}/synthetic_bad", "detection_type": "dataset"})
    check(not err and 0 <= ood_ds.get("nfrd", -1) <= 1, f"dataset nFRD = {ood_ds.get('nfrd')}")

    # --- nearest reference and paired comparison ---------------------------
    err, nr, _ = c.run("frd_nearest_reference", {"references": {"real-like": f"{data}/real", "shifted": f"{data}/synthetic_bad"}, "test_path": f"{data}/synthetic_good"})
    check(not err and nr["assigned_counts"]["real-like"] > nr["assigned_counts"]["shifted"], f"nearest reference: {nr.get('assigned_counts')}")
    check(os.path.exists(nr.get("csv", "")), "nearest-reference CSV written")
    err, pairs, _ = c.run("frd_compare_pairs", {"source_path": f"{data}/real", "output_path": f"{data}/real_blurred"})
    pi = pairs.get("interpretation", {})
    check(not err and pairs["n_pairs"] == 40 and pi.get("top_changed_features"), f"compare_pairs: {pairs.get('summary')}")
    check(pi.get("features_for_half_of_total_change", 0) > 3 and all(abs(t["effect_size"]) <= 2.5 for t in pi.get("top_changed_features", [])), "paired effect sizes are bounded and not dominated by one feature")

    # --- job flow, progress, cancel ----------------------------------------
    err, started, _ = c.call("frd_compute", {"reference_path": f"{data}/big", "comparison_path": f"{data}/real", "wait_seconds": 0})
    check(not err and started["status"] in ("queued", "running") and started.get("job_id"), "wait_seconds=0 returns a job_id")
    time.sleep(4)
    err, st, _ = c.call("frd_job_status", {"job_id": started["job_id"], "wait_seconds": 0})
    prog = st.get("progress", {})
    check(st["status"] == "running" and prog.get("images_total") == 340, f"progress: {prog}")
    err, listing, _ = c.call("frd_job_status", {})
    check(any(j["job_id"] == started["job_id"] for j in listing["jobs"]), "job listing")
    err, canc, _ = c.call("frd_cancel_job", {"job_id": started["job_id"]})
    time.sleep(1)
    check(canc["status"] == "cancelled" and not worker_processes(), "cancel stops the worker and its children")

    c.notifications.clear()
    err, waited, _ = c.call("frd_compute", {"reference_path": f"{data}/big", "comparison_path": f"{data}/real", "wait_seconds": 12}, meta={"progressToken": "tok-1"})
    notes = [n for n in c.notifications if n["method"] == "notifications/progress"]
    check(waited["status"] == "running" and len(notes) >= 2 and notes[-1]["params"]["progressToken"] == "tok-1", f"{len(notes)} progress notifications while waiting")
    vals = [n["params"]["progress"] for n in notes]
    check(vals == sorted(vals) and len(set(vals)) == len(vals), "progress values increase")
    c.call("frd_cancel_job", {"job_id": waited["job_id"]})

    err, missing, _ = c.call("frd_compute", {"reference_path": f"{data}/does_not_exist", "comparison_path": f"{data}/real"})
    check(err and "not found" in missing["error"], "missing folder returns a clear error")
    err, unknown, _ = c.call("frd_job_status", {"job_id": "nope"})
    check(err, "unknown job id returns an error")

    c.close()
    time.sleep(1)
    check(not worker_processes(), "no worker processes left after the server exits")
    print(f"\n{failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1])
