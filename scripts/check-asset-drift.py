#!/usr/bin/env python3
"""Asset drift + provenance gate for generated imagery.

Catches the failure class where a *variant* of a subject is re-rendered instead
of derived from its anchor (e.g. a dark-mode image that is not the light image).

Dependency-light on purpose (Pillow only, no numpy) so it runs in CI and in any
harness. Emits a machine-readable drift_report.json.

Usage:
    python3 scripts/check-asset-drift.py --dir public/images
    python3 scripts/check-asset-drift.py --dir public/images --fail-on warn
    python3 scripts/check-asset-drift.py --dir public/images --json-out drift_report.json

Exit codes:
    0  no violations at/above the threshold
    1  violations found
    2  usage / IO error
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageFilter
except ImportError:  # pragma: no cover
    sys.stderr.write("Pillow is required: pip install pillow\n")
    raise SystemExit(2)

IMAGE_SUFFIXES = {".webp", ".png", ".jpg", ".jpeg", ".avif"}

# (pass_threshold, warn_threshold) on edge-mask IoU
FAMILY_THRESHOLDS = {
    "theme": (0.50, 0.25),        # paper/palette polarity flip
    "treatment": (0.50, 0.25),    # different art medium, same subject
    "composition": (0.35, 0.18),  # different crop / framing
    "aspect": (0.35, 0.18),       # different canvas ratio
    "responsive": (0.60, 0.40),   # must be a pure resize of the master (resampling loses edge detail)
    "accent": (0.60, 0.40),       # must be a deterministic recolour
    "social": (0.60, 0.40),       # must be a transform of the anchor
}

EDGE_THRESHOLD = 18
COMPARE_SIZE = (480, 268)  # normalised comparison canvas

# <stem>-<theme>[-<width>]  e.g. infrastructure-dark, infrastructure-dark-640
THEME_RE = re.compile(r"^(?P<stem>.+?)-(?P<theme>dark|light)(?:-(?P<width>\d{3,4}))?$")
# <stem>-<width>  e.g. hero-editorial-wash-640
WIDTH_RE = re.compile(r"^(?P<stem>.+?)-(?P<width>\d{3,4})$")


def edge_mask(path: Path, size=COMPARE_SIZE):
    """Polarity-independent structural fingerprint (edge magnitude)."""
    with Image.open(path) as im:
        grey = im.convert("L").resize(size, Image.LANCZOS)
    edges = grey.filter(ImageFilter.FIND_EDGES)
    return edges.point(lambda p: 255 if p > EDGE_THRESHOLD else 0, mode="1")


def white_pixels(mask) -> int:
    return mask.histogram()[255]


def edge_iou(a, b) -> float:
    inter = white_pixels(ImageChops.logical_and(a, b))
    union = white_pixels(ImageChops.logical_or(a, b))
    if union == 0:
        return 0.0
    return inter / union


def brightness_delta(p1: Path, p2: Path, size=COMPARE_SIZE) -> float:
    def mean_luma(p):
        with Image.open(p) as im:
            g = im.convert("L").resize(size, Image.LANCZOS)
        hist = g.histogram()
        total = sum(hist) or 1
        return sum(i * n for i, n in enumerate(hist)) / total

    return abs(mean_luma(p1) - mean_luma(p2)) / 255.0


def classify(family: str, iou: float) -> str:
    passed, warned = FAMILY_THRESHOLDS.get(family, (0.50, 0.25))
    if iou >= passed:
        return "pass"
    if iou >= warned:
        return "warn"
    return "fail"


def _slots():
    return {"master": None, "light": None, "dark": None, "dark_sizes": set(), "master_sizes": set()}


def scan(root: Path):
    """Discover variants by naming convention.

    base-stem -> {
        "master":       full-size unsuffixed asset (the light/anchor when present)
        "light"/"dark": full-size theme variants
        "dark_sizes":   width derivatives of the dark variant
        "master_sizes": width derivatives of the master/anchor
    }

    Supports both conventions present in this repo:
        hero-editorial-wash.webp + hero-editorial-wash-dark.webp + -640.webp
        infrastructure-light.webp + infrastructure-dark.webp + -dark-640.webp
    """
    files = [p for p in sorted(root.rglob("*")) if p.suffix.lower() in IMAGE_SUFFIXES]
    buckets: dict[str, dict] = {}

    for p in files:
        m = THEME_RE.match(p.stem)
        w = WIDTH_RE.match(p.stem)

        if m and m.group("width"):  # infrastructure-dark-640
            base = str(p.parent / m.group("stem"))
            slot = buckets.setdefault(base, _slots())
            slot["dark_sizes" if m.group("theme") == "dark" else "master_sizes"].add(p)
        elif m:  # infrastructure-dark
            base = str(p.parent / m.group("stem"))
            buckets.setdefault(base, _slots())[m.group("theme")] = p
        elif w:  # hero-editorial-wash-640
            base = str(p.parent / w.group("stem"))
            buckets.setdefault(base, _slots())["master_sizes"].add(p)
        else:  # hero-editorial-wash
            base = str(p.parent / p.stem)
            buckets.setdefault(base, _slots())["master"] = p

    return {k: v for k, v in buckets.items() if v.get("master") or v.get("light") or v.get("dark")}


def check_pairs(root: Path):
    pairs = []
    for stem, variants in scan(root).items():
        stem_path = Path(stem)

        # --- theme pair: light anchor vs dark variant -------------------------
        anchor = variants.get("light") or variants.get("master")
        dark = variants.get("dark")
        if anchor and dark:
            pairs.append(
                {
                    "stem": stem_path.name,
                    "family": "theme",
                    "anchor": str(anchor.relative_to(root)),
                    "variant": str(dark.relative_to(root)),
                    "edge_iou": round(edge_iou(edge_mask(anchor), edge_mask(dark)), 4),
                    "brightness_delta": round(brightness_delta(anchor, dark), 4),
                }
            )

        # --- responsive derivatives of the anchor and of the dark variant -----
        for family, master, sizes in (
            ("responsive", anchor, variants.get("master_sizes", set())),
            ("responsive", dark, variants.get("dark_sizes", set())),
        ):
            if not master:
                continue
            for variant in sorted(sizes, key=lambda p: p.name):
                pairs.append(
                    {
                        "stem": stem_path.name,
                        "family": family,
                        "anchor": str(master.relative_to(root)),
                        "variant": str(variant.relative_to(root)),
                        "edge_iou": round(edge_iou(edge_mask(master), edge_mask(variant)), 4),
                        "brightness_delta": round(brightness_delta(master, variant), 4),
                    }
                )

    for entry in pairs:
        entry["verdict"] = classify(entry["family"], entry["edge_iou"])
    return pairs


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def provenance_audit(root: Path, ledger_path: Path | None):
    """Return (unregistered, tampered). No ledger => everything is unregistered."""
    files = [p for p in sorted(root.rglob("*")) if p.suffix.lower() in IMAGE_SUFFIXES]
    if ledger_path is None or not ledger_path.exists():
        return [str(p.relative_to(root)) for p in files], []

    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    entries = ledger.get("assets", ledger)
    unregistered, tampered = [], []
    for p in files:
        rel = str(p.relative_to(root))
        rec = entries.get(rel) or entries.get(str(p))
        if not rec:
            unregistered.append(rel)
        elif rec.get("sha256") and rec["sha256"] != sha256_of(p):
            tampered.append(rel)
    return unregistered, tampered


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Asset drift + provenance gate")
    ap.add_argument("--dir", default="public/images", help="image root to audit")
    ap.add_argument("--fail-on", choices=["warn", "fail"], default="fail", help="violation level that exits 1")
    ap.add_argument("--provenance", default=None, help="path to _provenance.json (default: <dir>/_provenance.json)")
    ap.add_argument("--json-out", default=None, help="write machine-readable report here")
    ap.add_argument("--quiet", action="store_true", help="only emit the JSON report")
    args = ap.parse_args(argv)

    root = Path(args.dir)
    if not root.is_dir():
        sys.stderr.write(f"not a directory: {root}\n")
        return 2

    ledger = Path(args.provenance) if args.provenance else root / "_provenance.json"
    pairs = check_pairs(root)
    unregistered, tampered = provenance_audit(root, ledger)

    def violated(v):
        if args.fail_on == "fail":
            return v == "fail"
        return v in ("fail", "warn")

    any_failed = any(violated(p["verdict"]) for p in pairs) or bool(tampered)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "root": str(root),
        "thresholds": {k: {"pass": v[0], "warn": v[1]} for k, v in FAMILY_THRESHOLDS.items()},
        "pairs": pairs,
        "unregistered": unregistered,
        "tampered": tampered,
        "any_failed": any_failed,
    }

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2), encoding="utf-8")

    if not args.quiet:
        print(f"Asset drift gate — {root}")
        print(f"{'stem':26} {'family':11} {'edgeIoU':>8} {'brightΔ':>8}  verdict")
        print("-" * 68)
        for p in pairs:
            print(
                f"{p['stem'][:26]:26} {p['family']:11} {p['edge_iou']:8.3f} "
                f"{p['brightness_delta']:8.3f}  {p['verdict'].upper()}"
            )
        if not pairs:
            print("(no variant pairs discovered)")
        print()
        if unregistered:
            print(f"Unregistered (no provenance record): {len(unregistered)}")
            for u in unregistered[:12]:
                print(f"  - {u}")
            if len(unregistered) > 12:
                print(f"  … and {len(unregistered) - 12} more")
        if tampered:
            print(f"Tampered (sha256 mismatch): {len(tampered)}")
            for t in tampered:
                print(f"  - {t}")
        if not unregistered and not tampered:
            print(f"Provenance: OK ({len(pairs)} pairs, ledger {ledger})")
        print()
        print("RESULT:", "FAIL" if any_failed else "PASS")

    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
