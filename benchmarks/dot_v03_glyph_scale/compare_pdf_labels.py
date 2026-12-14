import importlib.util
import json
from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor

repo = Path.cwd()
base = Path("/workspace/figure-development")
sys.path.insert(0, str(repo / "skills/figure-rebuilt/scripts"))
from panel_labels import detect_labels
import panel_glyphs
assert Path(panel_glyphs.__file__).resolve().is_relative_to(repo)
site = base / "v03-source-comparison"
spec = importlib.util.spec_from_file_location("previous_audit", site / "compare_unassisted.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
old.detect_labels = detect_labels
with ThreadPoolExecutor(max_workers=3) as workers:
    predictions = list(workers.map(old.infer, old.inputs))
private = base / "v03-dot-glyph-scale"
private.mkdir(exist_ok=True)
(private / "predictions.json").write_text(json.dumps(predictions))
previous = {r["id"]:r["candidates"] for r in json.loads((site/"highres_unassisted.json").read_text())}
current = {r["id"]:r["candidates"] for r in predictions}
gold = json.loads((base/"blind-v03-r2/gold.json").read_text())["figures"]
audited = {(v["id"],v["label"]):v["tight_visible_ink_bbox"] for v in json.loads((site/"audit_scored.json").read_text())}
all_results = {}
for key, output in (("original_pdf",previous),("multiscale_pdf",current)):
    identity = overlap = tight = 0
    for item in gold:
        if not item["answerable"]: continue
        for target in item["panels"]:
            hits = [v["bbox_jpeg"] for v in output[item["id"]] if v["label"]==target["label"]]
            identity += bool(hits)
            overlap += any(old.box_iou(b,target["label_bbox_px"])>=.5 for b in hits)
            ref = audited.get((item["id"],target["label"]))
            tight += bool(ref) and any(old.box_iou(b,ref)>=.5 for b in hits)
    all_results[key] = dict(identity=identity,frozen_box=overlap,targeted_audit_box=tight)
all_results["new_glyph_candidates"] = {g["id"]:[v["label"] for v in g["candidates"] if "search_scale" in v] for g in predictions if any("search_scale" in v for v in g["candidates"])}
(private / "paired_summary.json").write_text(json.dumps(all_results,indent=2))
print(json.dumps(all_results,indent=2))
