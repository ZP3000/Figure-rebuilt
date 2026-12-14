"""Preflight a proposed V0.3 holdout against explicitly supplied exposures.

This checks manifest membership only. It never loads figures, gold, or predictions,
and cannot prove independence from an incomplete exposure history.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote

DOI = re.compile(r"10\.\d{4,9}/[^\s?#]+", re.ASCII)
SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)


def normalize_doi(value):
    if not isinstance(value, str):
        raise ValueError("Each figure must have an explicit DOI")
    value = value.strip()
    resolver = re.match(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", value, re.I)
    if resolver:
        value = value[resolver.end():]
    value = unquote(value).lower()
    if not DOI.fullmatch(value):
        raise ValueError(f"Invalid DOI: {value!r}")
    return value


def normalize_sha(value):
    if not isinstance(value, str) or not SHA.fullmatch(value.lower()):
        raise ValueError("Expected 64 hexadecimal SHA-256 characters")
    return value.lower()


def load_manifest(path):
    data = path.read_bytes()
    rows = json.loads(data)["figures"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty figures array")
    ids = set()
    keys = {"doi": set(), "image_sha256": set(), "pdf_sha256": set()}
    for row in rows:
        fid = row["id"]
        if not isinstance(fid, str) or not fid.strip() or fid in ids:
            raise ValueError(f"Empty or duplicate figure identifier: {fid!r}")
        ids.add(fid)
        keys["doi"].add(normalize_doi(row.get("doi")))
        image_sha = normalize_sha(row.get("image_sha256"))
        if image_sha in keys["image_sha256"]:
            raise ValueError(f"Duplicate figure image in manifest: {fid!r}")
        keys["image_sha256"].add(image_sha)
        if row.get("pdf_sha256") is not None:
            keys["pdf_sha256"].add(normalize_sha(row["pdf_sha256"]))
    return keys, hashlib.sha256(data).hexdigest(), len(rows)


def audit(candidate, seen, prior_dois=()):
    seen = list(seen)
    prior_dois = {normalize_doi(doi) for doi in prior_dois}
    if not (seen or prior_dois):
        raise ValueError("At least one prior manifest or prior DOI is required")
    target, input_sha, count = load_manifest(candidate)
    used = {"doi": prior_dois, "image_sha256": set(), "pdf_sha256": set()}
    manifest_hashes = []
    for p in seen:
        keys, sha, _ = load_manifest(p)
        manifest_hashes.append(sha)
        for k in used:
            used[k].update(keys[k])
    overlaps = {k: sorted(target[k] & used[k]) for k in target}
    return {
        "isolated_from_supplied_history": not any(overlaps.values()),
        "candidate_manifest_sha256": input_sha,
        "history_manifest_sha256": manifest_hashes,
        "candidate_figure_count": count,
        "candidate_doi_count": len(target["doi"]),
        "history_doi_count": len(used["doi"]),
        "candidate_distinct_pdf_hashes": len(target["pdf_sha256"]),
        "history_distinct_pdf_hashes": len(used["pdf_sha256"]),
        "overlaps": overlaps,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--seen", type=Path, action="append", default=[])
    p.add_argument("--seen-doi", action="append", default=[])
    args = p.parse_args()
    result = audit(args.candidate, args.seen, args.seen_doi)
    print(json.dumps(result, indent=2))
    return 0 if result["isolated_from_supplied_history"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
