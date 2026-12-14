"""Prepare blind-to-predictions Labelme workspaces from verified PDF renders.

No old annotations, search windows, predicted labels, or figure captions are
read or copied. Use the same coordinate grid for both reviewers.
"""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

GUIDE = """# Independent subfigure-marker review

Open the PNGs in Labelme with rectangle mode (manual annotation only).
Do not view the other reviewer's labels, previous labels, predictions, or OCR.
Use the printed panel identity as the shape label (case-insensitive).
Box the visible marker and its necessary punctuation tightly. For "(a) 28 d",
enclose "(a)" but not "28 d". Do not box the panel, inset pointer, axis text,
or OCR search area. If uncertain record the reason separately; do not invent an
identity. Keep original pixel coordinates and do not resize the image.
Save one JSON per PNG in this reviewer's directory. A later adjudicator compares
identity and geometry on the original grid, resolves discrepancies against the
source, and versions the result without changing the old gold or threshold.
"""

def prepare(inputs: Path, alignment: Path, renders: Path, destination: Path):
    """Verify all source inputs before creating either reviewer directory."""
    figures = json.loads(inputs.read_text())["figures"]
    aligned = {r["id"]: r for r in json.loads(alignment.read_text())}
    files = []
    seen = set()
    for row in figures:
        name = row["name"]
        if not name or Path(name).name != name or name in seen:
            raise ValueError("Unsafe or duplicate figure name")
        seen.add(name)
        source = renders / (name + "-pdf.png")
        record = aligned[row["id"]]
        digest = sha256(source.read_bytes()).hexdigest()
        if not record["alignment_verified"] or digest != record["pdf_crop_sha256"]:
            raise ValueError(f"Unverified PDF crop: {name}")
        files.append((source, dict(figure_id=row["id"], image=source.name, sha256=digest)))
    destination.mkdir(parents=True, exist_ok=False)
    manifest = [row for _, row in files]
    for role in ("reviewer-a", "reviewer-b"):
        folder = destination / role
        folder.mkdir()
        for source, _ in files:
            shutil.copyfile(source, folder / source.name)
        (folder / "README.md").write_text(GUIDE)
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return len(manifest)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "alignment", "renders", "destination"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    print("Verified crops per reviewer:", prepare(**vars(args)))

if __name__ == "__main__":
    main()
