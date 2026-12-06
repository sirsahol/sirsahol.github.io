"""Tests for the asset drift gate.

Covers structural agreement (zero-normalised cross-correlation on polarity-invariant
gradient magnitude) and all polarity-invariant palette / RGBA vignette axes:
  - grad_ncc (theme/treatment >= 0.70 pass / 0.55 warn; responsive >= 0.80 / 0.65)
  - chroma_delta in [-0.10, +0.045] for theme (symmetric d_chroma <= 0.045 for transforms)
  - pigment_bleed <= 0.065
  - hue_cos >= 0.65
  - paper_drop >= 0.35 and variant_paper_luma <= 0.35
  - vignette_cast_delta <= 10 (when RGBA corners have alpha < 250)

Run: python3 -m pytest scripts/test_check_asset_drift.py -q
"""

import importlib.util
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw


@pytest.fixture(scope="module")
def gate():
    path = Path(__file__).with_name("check-asset-drift.py")
    spec = importlib.util.spec_from_file_location("check_asset_drift", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _scene(path, paper, ink, accent=None, size=(480, 268)):
    """Circle + crossing lines + optional accent rectangle on flat paper."""
    img = Image.new("RGB", size, paper)
    d = ImageDraw.Draw(img)
    sx, sy = size[0] / 480.0, size[1] / 268.0
    w7 = max(1, round(7 * sx))
    w6 = max(1, round(6 * sx))
    w5 = max(1, round(5 * sx))
    d.ellipse([round(140 * sx), round(60 * sy), round(340 * sx), round(210 * sy)], outline=ink, width=w7)
    d.line([round(40 * sx), round(40 * sy), round(440 * sx), round(220 * sy)], fill=ink, width=w6)
    d.line([round(40 * sx), round(220 * sy), round(440 * sx), round(40 * sy)], fill=ink, width=w6)
    d.rectangle([round(30 * sx), round(30 * sy), round(90 * sx), round(70 * sy)], outline=ink, width=w5)
    if accent is not None:
        d.rectangle([round(190 * sx), round(105 * sy), round(290 * sx), round(165 * sy)], fill=accent)
    img.save(path)
    return path


def _rgba_vignette_scene(path, paper_ring, ink, corner_alpha=0):
    """RGBA scene with transparent outer corners and an opaque outer-25% border ring."""
    w, h = 480, 268
    img = Image.new("RGBA", (w, h), paper_ring + (corner_alpha,))
    d = ImageDraw.Draw(img)
    # Opaque ring covering outer 25% except a small corner cutout so corners remain alpha < 250
    d.rectangle([20, 20, w - 21, h - 21], fill=paper_ring + (255,))
    d.ellipse([140, 60, 340, 210], outline=ink + (255,), width=7)
    d.line([40, 40, 440, 220], fill=ink + (255,), width=6)
    d.line([40, 220, 440, 40], fill=ink + (255,), width=6)
    img.save(path)
    return path


def test_family_thresholds_active(gate):
    """Ensure the dead 0.50 threshold bug is fixed and responsive uses 0.80/0.65."""
    assert gate.FAMILY_THRESHOLDS["theme"] == (0.70, 0.55)
    assert gate.FAMILY_THRESHOLDS["treatment"] == (0.70, 0.55)
    assert gate.FAMILY_THRESHOLDS["responsive"] == (0.80, 0.65)


def test_correct_theme_variant_passes(gate, tmp_path):
    """A real polarity flip (paper inverted, chroma/ink/hue preserved) must PASS."""
    light = _scene(tmp_path / "a-light.png", (250, 246, 238), (40, 40, 40), accent=(210, 145, 50))
    dark = _scene(tmp_path / "a-dark.png", (20, 17, 13), (210, 210, 210), accent=(200, 138, 45))
    res = gate.evaluate_pair(light, dark, "theme")
    assert res["verdict"] == "pass", res
    assert res["grad_ncc"] >= gate.STRUCT_NCC_PASS
    assert res["d_chroma"] <= gate.D_CHROMA_PASS
    assert res["pigment_bleed"] <= gate.PIGMENT_BLEED_PASS
    assert res["hue_cos"] >= gate.HUE_COS_PASS
    assert res["paper_drop"] >= gate.PAPER_POLARITY_MIN
    assert res["variant_paper_luma"] <= gate.PAPER_DARK_MAX
    assert res["vignette_cast_delta"] is None


def test_rgba_aligned_vignette_passes(gate, tmp_path):
    """RGBA dark vignette whose outer opaque ring matches warm DARK_PAPER cast passes."""
    light = _rgba_vignette_scene(tmp_path / "v-light.png", (250, 246, 238), (40, 40, 40))
    # DARK_PAPER is (20, 17, 13), b - r = -7; (22, 18, 14) has b - r = -8 -> delta = 1 <= 10.
    dark = _rgba_vignette_scene(tmp_path / "v-dark.png", (22, 18, 14), (215, 215, 215))
    res = gate.evaluate_pair(light, dark, "theme")
    assert res["verdict"] == "pass", res
    assert res["vignette_cast_delta"] is not None
    assert res["vignette_cast_delta"] <= gate.VIGNETTE_CAST_MAX


def test_rgba_cool_halo_fails(gate, tmp_path):
    """RGBA dark vignette with a cool blue outer ring against warm DARK_PAPER must FAIL."""
    light = _rgba_vignette_scene(tmp_path / "h-light.png", (250, 246, 238), (40, 40, 40))
    # Cool outer ring: (14, 18, 30), b - r = +16 vs DARK_PAPER (-7) -> delta = 23 > 10.
    dark = _rgba_vignette_scene(tmp_path / "h-dark.png", (14, 18, 30), (215, 215, 215))
    res = gate.evaluate_pair(light, dark, "theme")
    assert res["verdict"] == "fail", res
    assert res["vignette_cast_delta"] is not None
    assert res["vignette_cast_delta"] > gate.VIGNETTE_CAST_MAX
    assert any("halo" in r for r in res["reasons"]), res["reasons"]


def test_medium_swap_fails_on_d_chroma_and_pigment_bleed(gate, tmp_path):
    """High grad_ncc with saturated medium swap must FAIL on d_chroma & pigment_bleed."""
    light = _scene(tmp_path / "b-light.png", (250, 246, 238), (40, 40, 40))
    dark = _scene(tmp_path / "b-dark.png", (20, 17, 13), (40, 200, 250))
    res = gate.evaluate_pair(light, dark, "theme")
    assert res["grad_ncc"] >= gate.STRUCT_NCC_PASS, res
    assert res["d_chroma"] > gate.D_CHROMA_PASS
    assert res["pigment_bleed"] > gate.PIGMENT_BLEED_PASS
    assert res["verdict"] == "fail", res
    assert any("MEDIUM SWAP" in r for r in res["reasons"]), res["reasons"]


def test_pigment_bleed_fails_even_if_d_chroma_matches(gate, tmp_path):
    """Painting colour onto anchor greyscale ink fails pigment_bleed even when mean chroma matches."""
    # Anchor: greyscale ink + chromatic centre block.
    light = _scene(tmp_path / "p-light.png", (250, 246, 238), (40, 40, 40), accent=(230, 110, 30))
    # Variant: turns ink blue while desaturating centre block so overall subj_chroma stays close.
    dark = _scene(tmp_path / "p-dark.png", (20, 17, 13), (95, 135, 210), accent=(185, 135, 95))
    res = gate.evaluate_pair(light, dark, "theme")
    assert res["pigment_bleed"] > gate.PIGMENT_BLEED_PASS, res
    assert res["verdict"] == "fail", res


def test_hue_shift_fails(gate, tmp_path):
    """Shifting chromatic accent hue while keeping d_chroma & greyscale ink must FAIL."""
    light = _scene(tmp_path / "c-light.png", (250, 246, 238), (40, 40, 40), accent=(230, 80, 40))
    dark = _scene(tmp_path / "c-dark.png", (20, 17, 13), (210, 210, 210), accent=(40, 120, 230))
    res = gate.evaluate_pair(light, dark, "theme")
    assert res["grad_ncc"] >= gate.STRUCT_NCC_PASS, res
    assert res["d_chroma"] <= gate.D_CHROMA_PASS, res
    assert res["pigment_bleed"] <= gate.PIGMENT_BLEED_PASS, res
    assert res["hue_cos"] < gate.HUE_COS_PASS, res
    assert res["verdict"] == "fail", res


def test_directional_glaze_chroma_rule(gate, tmp_path):
    """Theme allows dark-paper glaze attenuation ([-0.10, +0.045]) but rejects inflation and wipeout."""
    light = _scene(tmp_path / "g-light.png", (250, 246, 238), (40, 40, 40), accent=(230, 130, 40))

    # Glaze attenuation: ~-0.076 chroma_delta (in [-0.10, +0.045]) -> PASS.
    dark_glaze = _scene(tmp_path / "g-dark-glaze.png", (20, 17, 13), (210, 210, 210), accent=(215, 138, 70))
    res_glaze = gate.evaluate_pair(light, dark_glaze, "theme")
    assert -gate.D_CHROMA_DROP_MAX <= res_glaze["chroma_delta"] <= -0.05, res_glaze
    assert res_glaze["verdict"] == "pass", res_glaze

    # Upward chroma inflation: ~+0.061 (> +0.045) -> FAIL.
    dark_inflated = _scene(tmp_path / "g-dark-inflated.png", (20, 17, 13), (210, 210, 210), accent=(248, 128, 22))
    res_inflated = gate.evaluate_pair(light, dark_inflated, "theme")
    assert res_inflated["chroma_delta"] > gate.D_CHROMA_PASS, res_inflated
    assert res_inflated["verdict"] == "fail", res_inflated

    # Extreme chroma wipeout: ~-0.140 (< -0.10) -> FAIL.
    dark_wiped = _scene(tmp_path / "g-dark-wiped.png", (20, 17, 13), (210, 210, 210), accent=(175, 118, 68))
    res_wiped = gate.evaluate_pair(light, dark_wiped, "theme")
    assert res_wiped["chroma_delta"] < -gate.D_CHROMA_DROP_MAX, res_wiped
    assert res_wiped["verdict"] == "fail", res_wiped


def test_paper_polarity_not_inverted_fails(gate, tmp_path):
    """Theme variant that stays on light paper must FAIL."""
    light = _scene(tmp_path / "l-light.png", (250, 246, 238), (40, 40, 40))
    not_dark = _scene(tmp_path / "l-dark.png", (240, 236, 228), (50, 50, 50))
    res = gate.evaluate_pair(light, not_dark, "theme")
    assert res["paper_drop"] < gate.PAPER_POLARITY_MIN
    assert res["verdict"] == "fail", res


def test_polarity_invariance_of_grad_ncc(gate, tmp_path):
    """Exact palette inversion scores ~1.0; zero-variance vectors return 0.0."""
    light = _scene(tmp_path / "d.png", (240, 238, 232), (40, 40, 40))
    inv_path = tmp_path / "d-inv.png"
    Image.eval(Image.open(light).convert("RGB"), lambda v: 255 - v).save(inv_path)
    assert gate.grad_ncc(light, inv_path) >= 0.98

    blank = tmp_path / "d-blank.png"
    Image.new("RGB", (480, 268), (240, 238, 232)).save(blank)
    assert gate.grad_ncc(light, blank) < gate.STRUCT_NCC_WARN
    assert gate._normalised_cross_correlation(b"\x00" * 100, b"\x05" * 100) == 0.0


def test_structural_drift_fails(gate, tmp_path):
    """Unrelated subjects fail structural ZNCC."""
    a = _scene(tmp_path / "e-a.png", (250, 246, 238), (40, 40, 40))
    unrelated = tmp_path / "e-unrelated.png"
    img = Image.new("RGB", (480, 268), (20, 17, 13))
    ImageDraw.Draw(img).ellipse([380, 200, 440, 258], fill=(210, 210, 210))
    img.save(unrelated)
    assert gate.grad_ncc(a, unrelated) < gate.STRUCT_NCC_WARN
    assert gate.evaluate_pair(a, unrelated, "theme")["verdict"] == "fail"


def test_responsive_downscale_passes_but_rerender_fails(gate, tmp_path):
    """Pure resize passes responsive (>= 0.80); re-render fails."""
    master = _scene(tmp_path / "f.png", (250, 246, 238), (40, 40, 40), size=(960, 536))
    small = tmp_path / "f-640.png"
    Image.open(master).resize((640, 358), Image.LANCZOS).save(small)
    res_ok = gate.evaluate_pair(master, small, "responsive")
    assert res_ok["verdict"] == "pass", res_ok
    assert res_ok["grad_ncc"] >= 0.80

    # A different composition at the same size is a re-render, not a resize.
    rerender = tmp_path / "f-rerender.png"
    img = Image.new("RGB", (960, 536), (250, 246, 238))
    ImageDraw.Draw(img).rectangle([600, 360, 920, 500], fill=(40, 40, 40))
    img.save(rerender)
    assert gate.evaluate_pair(master, rerender, "responsive")["verdict"] == "fail"


def test_cli_flags_and_json_report_schema(gate, tmp_path):
    """CLI flags --dir, --fail-on, --json-out emit expected backward-compatible JSON."""
    _scene(tmp_path / "item-light.png", (250, 246, 238), (40, 40, 40))
    _scene(tmp_path / "item-dark.png", (20, 17, 13), (210, 210, 210))
    report_path = tmp_path / "drift_report.json"

    rc = gate.main(["--dir", str(tmp_path), "--fail-on", "fail", "--json-out", str(report_path), "--quiet"])
    assert rc == 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert set(report.keys()) >= {
        "generated_at", "root", "thresholds", "pairs", "unregistered", "tampered", "any_failed",
    }
    assert report["any_failed"] is False
    assert len(report["pairs"]) == 1
    pair = report["pairs"][0]
    assert set(pair.keys()) >= {
        "stem", "family", "anchor", "variant", "grad_ncc", "edge_iou",
        "d_chroma", "chroma_delta", "pigment_bleed", "hue_cos", "paper_drop",
        "variant_paper_luma", "vignette_cast_delta", "brightness_delta",
        "verdict", "reasons",
    }
