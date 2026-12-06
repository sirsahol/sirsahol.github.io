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
import colorsys
import hashlib
import json
import math
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageFilter, ImageStat
except ImportError:  # pragma: no cover
    sys.stderr.write("Pillow is required: pip install pillow\n")
    raise SystemExit(2)

IMAGE_SUFFIXES = {".webp", ".png", ".jpg", ".jpeg", ".avif"}

# Target CSS --paper tokens for RGBA compositing and vignette cast checks.
LIGHT_PAPER = (250, 246, 238)  # #faf6ee
DARK_PAPER = (20, 17, 13)      # #14110d

# (pass_threshold, warn_threshold) on grad_ncc
FAMILY_THRESHOLDS = {
    "theme": (0.70, 0.55),        # paper/palette polarity flip
    "treatment": (0.70, 0.55),    # different art medium, same subject
    "composition": (0.35, 0.18),  # different crop / framing
    "aspect": (0.35, 0.18),       # different canvas ratio
    "responsive": (0.80, 0.65),   # must be a pure resize of the master
    "accent": (0.60, 0.40),       # must be a deterministic recolour
    "social": (0.60, 0.40),       # must be a transform of the anchor
}

COMPARE_SIZE = (480, 268)  # normalised comparison canvas

# Structural threshold (zero-normalised cross-correlation on |grad|) and
# polarity-invariant palette thresholds matching cip/drift.py.
STRUCT_NCC_PASS = 0.70
STRUCT_NCC_WARN = 0.55
D_CHROMA_PASS = 0.045
D_CHROMA_DROP_MAX = 0.10
PIGMENT_BLEED_PASS = 0.065
HUE_COS_PASS = 0.65
PAPER_POLARITY_MIN = 0.35  # anchor paper luma must exceed variant paper luma
PAPER_DARK_MAX = 0.35      # dark variant modal paper luma ceiling
VIGNETTE_CAST_MAX = 10.0   # max |median(b - r) - (DARK_PAPER[2] - DARK_PAPER[0])|

SUBJECT_DIST = 32          # RGB channel distance from modal paper for subject pixels
INK_DIST = 48              # RGB channel distance from modal paper for anchor ink pixels
INK_CHROMA_MAX = 0.04      # anchor greyscale ink abs_chroma ceiling
HUE_CHROMA_MIN = 0.08      # subject abs_chroma floor for hue histogram

# <stem>-<theme>[-<width>]  e.g. infrastructure-dark, infrastructure-dark-640
THEME_RE = re.compile(r"^(?P<stem>.+?)-(?P<theme>dark|light)(?:-(?P<width>\d{3,4}))?$")
# <stem>-<width>  e.g. hero-editorial-wash-640
WIDTH_RE = re.compile(r"^(?P<stem>.+?)-(?P<width>\d{3,4})$")


def _pixels(im: Image.Image) -> list:
    getter = getattr(im, "get_flattened_data", None) or im.getdata
    return list(getter())


def _has_alpha(im: Image.Image) -> bool:
    return "A" in im.getbands() or "transparency" in im.info


def load_rgb(path: Path, paper: tuple[int, int, int] = LIGHT_PAPER, size=COMPARE_SIZE) -> Image.Image:
    """Load an image resized to the comparison canvas, compositing RGBA onto paper."""
    with Image.open(path) as im:
        if _has_alpha(im):
            rgba = im.convert("RGBA").resize(size, Image.LANCZOS)
            bg = Image.new("RGBA", size, paper + (255,))
            return Image.alpha_composite(bg, rgba).convert("RGB")
        return im.convert("RGB").resize(size, Image.LANCZOS)


def grad_magnitude_from_rgb(rgb: Image.Image) -> Image.Image:
    """True gradient magnitude from a pre-composited RGB image, polarity-invariant."""
    grey = rgb.convert("L")
    pos = grey.filter(ImageFilter.FIND_EDGES)
    neg = Image.eval(grey, lambda v: 255 - v).filter(ImageFilter.FIND_EDGES)
    return ImageChops.lighter(pos, neg)


def grad_magnitude(path: Path, size=COMPARE_SIZE, paper: tuple[int, int, int] = LIGHT_PAPER) -> Image.Image:
    """True gradient magnitude, polarity-invariant by construction.

    PIL's FIND_EDGES kernel clips negative gradients, so a single pass is NOT
    polarity-invariant (an exact palette inversion scores 0.0). Fusing the
    positive and negated passes recovers |grad| without dilation. Do not
    "fix" this with MaxFilter dilation: that inflates the mask until unrelated
    renders overlap at ~0.90 and the gate stops detecting anything.
    """
    return grad_magnitude_from_rgb(load_rgb(path, paper=paper, size=size))


def _normalised_cross_correlation(a_bytes: bytes, b_bytes: bytes) -> float:
    """Zero-normalised cross-correlation of two equal-length byte vectors."""
    n = len(a_bytes)
    if not n or len(b_bytes) != n:
        return 0.0
    a_mean = sum(a_bytes) / n
    b_mean = sum(b_bytes) / n
    numerator = 0.0
    a_var = 0.0
    b_var = 0.0
    for a, b in zip(a_bytes, b_bytes):
        da = a - a_mean
        db = b - b_mean
        numerator += da * db
        a_var += da * da
        b_var += db * db
    if a_var <= 0.0 or b_var <= 0.0:
        return 0.0
    return numerator / math.sqrt(a_var * b_var)


def grad_ncc(
    path_a: Path,
    path_b: Path,
    size=COMPARE_SIZE,
    paper_a: tuple[int, int, int] = LIGHT_PAPER,
    paper_b: tuple[int, int, int] = DARK_PAPER,
) -> float:
    """Zero-normalised structural agreement, invariant to paper polarity. 1.0 = identical."""
    a = grad_magnitude(path_a, size=size, paper=paper_a)
    b = grad_magnitude(path_b, size=size, paper=paper_b)
    return _normalised_cross_correlation(a.tobytes(), b.tobytes())


def _abs_chroma(r: int, g: int, b: int) -> float:
    return (max(r, g, b) - min(r, g, b)) / 255.0


def _luma(r: int, g: int, b: int) -> float:
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def _modal_paper(px: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    buckets: dict[tuple[int, int, int], int] = {}
    for r, g, b in px:
        key = ((r >> 4) << 4, (g >> 4) << 4, (b >> 4) << 4)
        buckets[key] = buckets.get(key, 0) + 1
    if not buckets:
        return (0, 0, 0)
    return max(buckets, key=buckets.get)


def _palette_stats_from_rgb(rgb: Image.Image) -> dict:
    """Paper luminance, polarity-invariant subject chroma, and hue histogram."""
    px = _pixels(rgb)
    modal = _modal_paper(px)
    paper_luma = _luma(*modal)
    mr, mg, mb = modal

    chromas = []
    hue_hist = [0.0] * 12
    for r, g, b in px:
        if max(abs(r - mr), abs(g - mg), abs(b - mb)) > SUBJECT_DIST:
            c = _abs_chroma(r, g, b)
            chromas.append(c)
            if c > HUE_CHROMA_MIN:
                h = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)[0]
                hue_hist[min(11, int(h * 12))] += c

    total = sum(hue_hist)
    norm = [h / total for h in hue_hist] if total else hue_hist
    return {
        "paper": modal,
        "paper_luma": paper_luma,
        "subj_chroma": (sum(chromas) / len(chromas)) if chromas else 0.0,
        "hue_hist": norm,
        "pixels": px,
    }


def palette_stats(path: Path, size=COMPARE_SIZE, paper: tuple[int, int, int] = LIGHT_PAPER) -> dict:
    """Compute palette statistics for an image file."""
    return _palette_stats_from_rgb(load_rgb(path, paper=paper, size=size))


def pigment_bleed(
    anchor_px: list[tuple[int, int, int]],
    variant_px: list[tuple[int, int, int]],
    anchor_modal: tuple[int, int, int],
) -> float:
    """Mean abs_chroma in variant at anchor greyscale-ink coordinates."""
    mr, mg, mb = anchor_modal
    total = 0.0
    count = 0
    for (ar, ag, ab), (vr, vg, vb) in zip(anchor_px, variant_px):
        if _abs_chroma(ar, ag, ab) <= INK_CHROMA_MAX and max(abs(ar - mr), abs(ag - mg), abs(ab - mb)) > INK_DIST:
            total += _abs_chroma(vr, vg, vb)
            count += 1
    return (total / count) if count else 0.0


def vignette_cast_delta(
    path: Path,
    size=COMPARE_SIZE,
    paper: tuple[int, int, int] = DARK_PAPER,
) -> float | None:
    """Measure warm/cool cast mismatch on outer opaque pixels of an RGBA vignette.

    When any corner pixel has alpha < 250, computes median (b - r) over opaque pixels
    (alpha >= 250) in the outer 25% border ring and compares to paper[2] - paper[0].
    """
    with Image.open(path) as im:
        if not _has_alpha(im):
            return None
        rgba = im.convert("RGBA").resize(size, Image.LANCZOS)
    w, h = size
    corners = (
        rgba.getpixel((0, 0))[3],
        rgba.getpixel((w - 1, 0))[3],
        rgba.getpixel((0, h - 1))[3],
        rgba.getpixel((w - 1, h - 1))[3],
    )
    if all(a >= 250 for a in corners):
        return None
    x_lo, x_hi = w * 0.25, w * 0.75
    y_lo, y_hi = h * 0.25, h * 0.75
    diffs = []
    for idx, (r, _g, b, a) in enumerate(_pixels(rgba)):
        if a < 250:
            continue
        x = idx % w
        y = idx // w
        if x < x_lo or x >= x_hi or y < y_lo or y >= y_hi:
            diffs.append(b - r)
    if not diffs:
        return None
    target_cast = paper[2] - paper[0]
    return abs(float(statistics.median(diffs)) - target_cast)


def hue_similarity(hist_a, hist_b) -> float:
    """Cosine similarity of chroma-weighted hue histograms.

    Hue survives a luminance remap, so a correct theme variant scores high and
    a medium swap (ink -> 3D render) scores low.
    """
    dot = sum(x * y for x, y in zip(hist_a, hist_b))
    na = sum(x * x for x in hist_a) ** 0.5
    nb = sum(y * y for y in hist_b) ** 0.5
    if na <= 0 or nb <= 0:
        return 1.0  # no chroma to compare; defer to the structural metric
    return dot / (na * nb)


def brightness_delta(
    p1: Path,
    p2: Path,
    size=COMPARE_SIZE,
    paper_a: tuple[int, int, int] = LIGHT_PAPER,
    paper_b: tuple[int, int, int] = DARK_PAPER,
) -> float:
    a = load_rgb(p1, paper=paper_a, size=size).convert("L")
    b = load_rgb(p2, paper=paper_b, size=size).convert("L")
    return abs(ImageStat.Stat(a).mean[0] - ImageStat.Stat(b).mean[0]) / 255.0


def _verdict_from(ratio: float, pass_at: float, warn_at: float) -> str:
    if ratio >= pass_at:
        return "pass"
    if ratio >= warn_at:
        return "warn"
    return "fail"


def _paper_for_same_polarity(path: Path) -> tuple[int, int, int]:
    m = THEME_RE.match(path.stem)
    if m and m.group("theme") == "dark":
        return DARK_PAPER
    return LIGHT_PAPER


def evaluate_pair(anchor: Path, variant: Path, family: str) -> dict:
    """Structural + polarity-invariant palette evaluation for an anchor/variant pair.

    Transform families (responsive/accent/social) must be pixel-derived, so a
    *high* structural match is the expectation and low palette delta is normal.
    Theme pairs must additionally preserve subject chroma, greyscale ink, hue
    distribution, paper polarity inversion, and dark-paper vignette cast.
    """
    if family in ("theme", "treatment"):
        paper_a, paper_b = LIGHT_PAPER, DARK_PAPER
    else:
        same_paper = _paper_for_same_polarity(anchor)
        paper_a, paper_b = same_paper, same_paper

    a_rgb = load_rgb(anchor, paper=paper_a, size=COMPARE_SIZE)
    v_rgb = load_rgb(variant, paper=paper_b, size=COMPARE_SIZE)

    ncc = _normalised_cross_correlation(
        grad_magnitude_from_rgb(a_rgb).tobytes(),
        grad_magnitude_from_rgb(v_rgb).tobytes(),
    )
    a_stats = _palette_stats_from_rgb(a_rgb)
    v_stats = _palette_stats_from_rgb(v_rgb)

    chroma_delta = v_stats["subj_chroma"] - a_stats["subj_chroma"]
    d_chroma = abs(chroma_delta)
    bleed = pigment_bleed(a_stats["pixels"], v_stats["pixels"], a_stats["paper"])
    hue = hue_similarity(a_stats["hue_hist"], v_stats["hue_hist"])
    paper_drop = a_stats["paper_luma"] - v_stats["paper_luma"]
    v_paper_luma = v_stats["paper_luma"]
    vig_cast = vignette_cast_delta(variant, size=COMPARE_SIZE, paper=DARK_PAPER) if family == "theme" else None
    b_delta = abs(
        ImageStat.Stat(a_rgb.convert("L")).mean[0] - ImageStat.Stat(v_rgb.convert("L")).mean[0]
    ) / 255.0

    pass_at, warn_at = FAMILY_THRESHOLDS.get(family, (STRUCT_NCC_PASS, STRUCT_NCC_WARN))
    verdict = _verdict_from(ncc, pass_at, warn_at)

    reasons = []
    if verdict == "fail":
        reasons.append(f"grad_ncc {ncc:.3f} < {warn_at:.2f}")
    elif verdict == "warn":
        reasons.append(f"grad_ncc {ncc:.3f} < {pass_at:.2f}")

    if family == "theme":
        paper_ok = paper_drop >= PAPER_POLARITY_MIN and v_paper_luma <= PAPER_DARK_MAX
        if paper_ok:
            reasons.append("paper polarity inverted")
        else:
            reasons.append(
                f"paper polarity NOT inverted (drop {paper_drop:+.2f}, dark_luma {v_paper_luma:.2f})"
            )

        chroma_ok = -D_CHROMA_DROP_MAX <= chroma_delta <= D_CHROMA_PASS
        if chroma_ok:
            reasons.append("subject chroma consistent")
        elif chroma_delta > D_CHROMA_PASS:
            reasons.append(
                f"MEDIUM SWAP: subject chroma {a_stats['subj_chroma']:.3f}->{v_stats['subj_chroma']:.3f} "
                f"(chroma_delta {chroma_delta:+.3f} > +{D_CHROMA_PASS})"
            )
        else:
            reasons.append(
                f"MEDIUM SWAP: subject chroma {a_stats['subj_chroma']:.3f}->{v_stats['subj_chroma']:.3f} "
                f"(chroma_delta {chroma_delta:+.3f} < -{D_CHROMA_DROP_MAX})"
            )

        bleed_ok = bleed <= PIGMENT_BLEED_PASS
        if bleed_ok:
            reasons.append("ink greyscale preserved")
        else:
            reasons.append(f"MEDIUM SWAP: pigment bleed {bleed:.3f} > {PIGMENT_BLEED_PASS}")

        hue_ok = hue >= HUE_COS_PASS
        if hue_ok:
            reasons.append("hue/cast preserved")
        else:
            reasons.append(f"hue/cast changed (cos {hue:.3f} < {HUE_COS_PASS})")

        vig_ok = vig_cast is None or vig_cast <= VIGNETTE_CAST_MAX
        if vig_cast is not None:
            if vig_ok:
                reasons.append(f"vignette cast aligned ({vig_cast:.1f} <= {VIGNETTE_CAST_MAX:.0f})")
            else:
                reasons.append(f"vignette halo cast delta {vig_cast:.1f} > {VIGNETTE_CAST_MAX:.0f}")

        if not (paper_ok and chroma_ok and bleed_ok and hue_ok and vig_ok):
            verdict = "fail"
    elif family in ("treatment", "composition", "aspect"):
        reasons.append(f"render family '{family}'")
    else:
        # transform family: require near-identity, allow resampling loss
        if family != "accent" and d_chroma > D_CHROMA_PASS:
            reasons.append(f"palette differs (d_chroma {d_chroma:.3f} > {D_CHROMA_PASS}) — not a pure transform")
            verdict = "fail"
        else:
            reasons.append("pixel-derived transform")

    return {
        "grad_ncc": round(ncc, 4),
        "edge_iou": round(ncc, 4),  # retained field name for report compatibility
        "d_chroma": round(d_chroma, 4),
        "chroma_delta": round(chroma_delta, 4),
        "pigment_bleed": round(bleed, 4),
        "hue_cos": round(hue, 4),
        "paper_drop": round(paper_drop, 4),
        "variant_paper_luma": round(v_paper_luma, 4),
        "vignette_cast_delta": round(vig_cast, 4) if vig_cast is not None else None,
        "brightness_delta": round(b_delta, 4),
        "verdict": verdict,
        "reasons": reasons,
    }


def classify(family: str, ncc: float) -> str:
    passed, warned = FAMILY_THRESHOLDS.get(family, (STRUCT_NCC_PASS, STRUCT_NCC_WARN))
    return _verdict_from(ncc, passed, warned)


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
            entry = {
                "stem": stem_path.name,
                "family": "theme",
                "anchor": str(anchor.relative_to(root)),
                "variant": str(dark.relative_to(root)),
            }
            entry.update(evaluate_pair(anchor, dark, "theme"))
            pairs.append(entry)

        # --- responsive derivatives of the anchor and of the dark variant -----
        for family, master, sizes in (
            ("responsive", anchor, variants.get("master_sizes", set())),
            ("responsive", dark, variants.get("dark_sizes", set())),
        ):
            if not master:
                continue
            for variant in sorted(sizes, key=lambda p: p.name):
                entry = {
                    "stem": stem_path.name,
                    "family": family,
                    "anchor": str(master.relative_to(root)),
                    "variant": str(variant.relative_to(root)),
                }
                entry.update(evaluate_pair(master, variant, family))
                pairs.append(entry)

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
        print(
            f"{'stem':24} {'family':10} {'gradNCC':>8} {'dChroma':>8} "
            f"{'bleed':>7} {'hueCos':>7} {'vigΔ':>6}  verdict"
        )
        print("-" * 82)
        for p in pairs:
            vig = f"{p['vignette_cast_delta']:6.1f}" if p["vignette_cast_delta"] is not None else f"{'-':>6}"
            print(
                f"{p['stem'][:24]:24} {p['family']:10} {p['grad_ncc']:8.3f} "
                f"{p['d_chroma']:8.3f} {p['pigment_bleed']:7.3f} {p['hue_cos']:7.3f} "
                f"{vig}  {p['verdict'].upper()}"
            )
            if p["verdict"] != "pass":
                fail_reasons = [
                    r for r in p["reasons"]
                    if any(k in r for k in ("NOT", "MEDIUM SWAP", "changed", "halo", "differs", "<"))
                ]
                if fail_reasons:
                    print(f"  -> {'; '.join(fail_reasons)}")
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
