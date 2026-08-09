# -*- coding: utf-8 -*-
"""
make_colab_package.py - Assemble a self-contained B4 training package for Colab.

The package was hand-assembled for colab/ (v1) and colab_v2/, which made it easy for a
snapshot to drift from the repo it was cut from -- and a B4 trained against a stale
snapshot is exactly the failure this project already hit once (weights trained on the
pre-calibration forward model scored worst on the calibrated one, see
docs/CH6_results_outline.md 6.11.1). This script cuts the snapshot reproducibly and
records which commit it came from.

`simulator/` is deliberately excluded: training reads pre-rendered .npz scenes, so the
package stays small and cannot silently re-render with the wrong forward model.

Run:  python -m tools.make_colab_package --out colab_v3
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FILES = [
    "config.py",
    "algorithms/__init__.py", "algorithms/base.py", "algorithms/b1_strongest.py",
    "algorithms/b2_oscfar.py", "algorithms/ours.py", "algorithms/b4_unet.py",
    "training/__init__.py", "training/b4_data.py", "training/dataset.py",
    "training/models.py", "training/train_b4.py",
]
NOTEBOOK = "b4_train_colab.ipynb"


def _git(*args):
    try:
        return subprocess.check_output(
            [r"C:\Program Files\Git\cmd\git.exe", *args], cwd=ROOT,
            stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "unknown"


def build(out_dir: str, notebook_from: str = "colab_v2"):
    dst = os.path.join(ROOT, out_dir)
    if os.path.exists(dst):
        print(f"[!] {out_dir}/ already exists -- refusing to overwrite. Remove it or pick another --out.")
        return 1

    for rel in FILES:
        src = os.path.join(ROOT, rel)
        if not os.path.exists(src):
            print(f"[!] missing source file: {rel}")
            return 1
        tgt = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(tgt), exist_ok=True)
        shutil.copy2(src, tgt)
    os.makedirs(os.path.join(dst, "training", "checkpoints"), exist_ok=True)

    nb_src = os.path.join(ROOT, notebook_from, NOTEBOOK)
    if os.path.exists(nb_src):
        shutil.copy2(nb_src, os.path.join(dst, NOTEBOOK))
    else:
        print(f"[!] notebook not found at {notebook_from}/{NOTEBOOK}; copy one in by hand")

    commit, date = _git("rev-parse", "--short", "HEAD"), _git("log", "-1", "--format=%cd", "--date=short")
    with open(os.path.join(dst, "PROVENANCE.md"), "w", encoding="utf-8") as f:
        f.write(f"# {out_dir}/ provenance\n\n"
                f"- cut from commit **{commit}** ({date}) by `tools/make_colab_package.py`\n"
                f"- `simulator/` intentionally excluded: training reads pre-rendered `.npz`,\n"
                f"  so this package cannot re-render scenes with a different forward model.\n"
                f"- the dataset this is meant to train on must be rendered by the SAME commit.\n"
                f"  Check `data/manifest.json` before training.\n")
    print(f"[ok] wrote {out_dir}/  (commit {commit})")
    for rel in FILES:
        print(f"     {rel}")
    _zip(out_dir)
    return 0


def _zip(out_dir: str):
    """Zip with POSIX separators.

    PowerShell's Compress-Archive writes entry names with backslashes, which the ZIP
    spec forbids (4.4.17.1: the separator is always '/'). Linux unzip then reads
    'colab_v3\\config.py' as a FILE NAME instead of a path, so the Colab setup cell
    unzips "successfully" and still leaves /content/<pkg>/config.py missing.
    """
    import zipfile
    zip_path = os.path.join(ROOT, f"{out_dir}.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    n = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, out_dir)):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for f in filenames:
                if f.endswith(".pyc"):
                    continue
                full = os.path.join(dirpath, f)
                z.write(full, os.path.relpath(full, ROOT).replace(os.sep, "/"))
                n += 1
        z.writestr(f"{out_dir}/training/checkpoints/.gitkeep", "")
    with zipfile.ZipFile(zip_path) as z:
        assert not [x for x in z.namelist() if "\\" in x], "backslash entries in zip"
    print(f"[ok] wrote {out_dir}.zip  ({os.path.getsize(zip_path)/1e6:.2f} MB, {n} files, POSIX paths)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", dest="out_dir", default="colab_v3")
    ap.add_argument("--notebook_from", default="colab_v2")
    sys.exit(build(**vars(ap.parse_args())))
