#!/usr/bin/env python3
"""Automated verification gate for Luoyu Blend TTC/TTF release builds.

Directly inspects:
  - dist/LuoyuBlend-Unhinted.ttc (12 subfonts)
  - dist/LuoyuBlend-Hinted.ttc   (12 subfonts)
  - dist/release/* + SHA256SUMS.txt

Asserts all 2:1 ratio, NFMono single-cell icon, Box Drawing, GSUB calt,
Hinting vs Unhinted, Windows GDI 4-weight naming, monospace flags, and
SIL OFL 1.1 metadata invariants. Exits non-zero on any failure.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTCollection

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DIST_DIR = ROOT_DIR / "dist"

ASCII_SAMPLES = ["A", "m", "0", "-", "|"]
BOX_SAMPLES = ["─", "│", "┌", "┼"]
CJK_SAMPLES = ["中", "文", "永", "霞", "鹜"]
PUA_SAMPLES = [0xE0B0, 0xE0A0, 0xF015, 0xE73C, 0xF120]

PUA_RANGES = ((0xE000, 0xF8FF), (0xF0000, 0xFFFFD))
POWERLINE_RANGES = ((0xE0A0, 0xE0DF), (0xEE00, 0xEE0B))

EXPECTED_FAMILIES = {
    "Luoyu Blend": {"en_width": 600, "hinted": False, "ps_prefix": "LuoyuBlend"},
    "Luoyu Blend Slim": {"en_width": 500, "hinted": False, "ps_prefix": "LuoyuBlendSlim"},
    "Luoyu Blend Hinted": {"en_width": 600, "hinted": True, "ps_prefix": "LuoyuBlendHinted"},
    "Luoyu Blend Slim Hinted": {"en_width": 500, "hinted": True, "ps_prefix": "LuoyuBlendSlimHinted"},
}


def in_ranges(cp: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    for s, e in ranges:
        if s <= cp <= e:
            return True
    return False


def get_win_name(font: Any, name_id: int) -> str:
    rec = font["name"].getName(name_id, platformID=3, platEncID=1, langID=0x0409)
    return rec.toUnicode() if rec else ""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def glyph_has_instructions(glyf: Any, gn: str) -> bool:
    """Fast check whether a TrueType glyph carries bytecode instructions."""
    raw = glyf.glyphs.get(gn)
    if raw is None:
        return False
    data = getattr(raw, "data", None)
    if data is not None:
        if len(data) < 10:
            return False
        n_contours = struct.unpack_from(">h", data, 0)[0]
        if n_contours > 0:
            offset = 10 + 2 * n_contours
            if offset + 2 <= len(data):
                return struct.unpack_from(">H", data, offset)[0] > 0
            return False
        if n_contours == 0:
            return False
        # Composite glyph (rare): fall back to full decompilation
    g = glyf[gn]
    return bool(hasattr(g, "program") and g.program and len(g.program.getBytecode()) > 0)


def glyph_x_bounds(glyf: Any, gn: str) -> tuple[int, int] | None:
    """Fast read of (xMin, xMax) from the binary TrueType glyph header."""
    raw = glyf.glyphs.get(gn)
    if raw is None:
        return None
    data = getattr(raw, "data", None)
    if data is not None:
        if len(data) < 10:
            return None
        n_contours, x_min, _y_min, x_max, _y_max = struct.unpack_from(">hhhhh", data, 0)
        if n_contours == 0:
            return None
        return (x_min, x_max)
    g = glyf[gn]
    if g.numberOfContours == 0:
        return None
    if g.xMin is None or g.xMax is None:
        g.recalcBounds(glyf)
    if g.xMin is None or g.xMax is None:
        return None
    return (g.xMin, g.xMax)


def verify_subfont(font: Any, expected_hinted: bool) -> dict[str, Any]:
    errors: list[str] = []

    # 1. Name table & pure ASCII check
    for rec in font["name"].names:
        val = rec.toUnicode()
        if not val.isascii():
            errors.append(f"Non-ASCII name record ID {rec.nameID}: {val!r}")

    id0 = get_win_name(font, 0)
    id1 = get_win_name(font, 1)
    id2 = get_win_name(font, 2)
    id4 = get_win_name(font, 4)
    id6 = get_win_name(font, 6)
    id13 = get_win_name(font, 13)
    id14 = get_win_name(font, 14)
    id16 = get_win_name(font, 16)
    id17 = get_win_name(font, 17)

    if id16 not in EXPECTED_FAMILIES:
        errors.append(f"Unexpected family name (ID 16): {id16!r}")
        en_width = 600
    else:
        spec = EXPECTED_FAMILIES[id16]
        en_width = spec["en_width"]
        if spec["hinted"] != expected_hinted:
            errors.append(f"Family {id16!r} found in wrong TTC (hinted={expected_hinted})")
        if not id6.startswith(spec["ps_prefix"] + "-"):
            errors.append(f"PostScript name {id6!r} does not start with {spec['ps_prefix']}-")

    cn_width = en_width * 2

    # PostScript Name constraints
    if not id6 or not id6.isascii() or " " in id6 or len(id6.encode("ascii")) > 63:
        errors.append(f"Invalid PostScript name (ID 6): {id6!r}")

    # Windows GDI 4-weight compatibility for Medium / Medium Italic
    if id17 in ("Medium", "Medium Italic"):
        expected_id1 = f"{id16} Medium"
        expected_id2 = "Regular" if id17 == "Medium" else "Italic"
        if id1 != expected_id1:
            errors.append(f"GDI Medium ID 1 mismatch: got {id1!r}, expected {expected_id1!r}")
        if id2 != expected_id2:
            errors.append(f"GDI Medium ID 2 mismatch: got {id2!r}, expected {expected_id2!r}")
    else:
        if id1 != id16:
            errors.append(f"GDI ID 1 mismatch: got {id1!r}, expected {id16!r}")
        if id2 != id17:
            errors.append(f"GDI ID 2 mismatch: got {id2!r}, expected {id17!r}")

    # OFL 1.1 copyright & license metadata
    for kw in ("Maple Mono", "LXGW WenKai", "LXGW ZhenKai", "Nerd Fonts"):
        if kw not in id0:
            errors.append(f"nameID 0 missing attribution: {kw!r}")
    if "SIL Open Font License" not in id13 or "1.1" not in id13:
        errors.append(f"nameID 13 missing SIL OFL 1.1 notice: {id13!r}")
    if "https://scripts.sil.org/OFL" not in id14:
        errors.append(f"nameID 14 missing OFL URL: {id14!r}")

    # 2. Monospace flags
    is_fixed = font["post"].isFixedPitch
    panose_prop = font["OS/2"].panose.bProportion
    if is_fixed != 1:
        errors.append(f"post.isFixedPitch={is_fixed} (expected 1)")
    if panose_prop != 9:
        errors.append(f"OS/2.panose.bProportion={panose_prop} (expected 9)")

    # 3. GSUB calt check
    has_calt = False
    if "GSUB" in font and font["GSUB"].table.FeatureList:
        has_calt = any(
            fr.FeatureTag == "calt"
            for fr in font["GSUB"].table.FeatureList.FeatureRecord
        )
    if not has_calt:
        errors.append("GSUB table missing 'calt' ligature feature")

    # 4. Glyph widths
    cmap = font["cmap"].getBestCmap() or {}
    hmtx = font["hmtx"]
    glyf = font["glyf"]

    ascii_widths: dict[str, int | None] = {}
    for ch in ASCII_SAMPLES:
        gn = cmap.get(ord(ch))
        w = hmtx[gn][0] if gn else None
        ascii_widths[ch] = w
        if w != en_width:
            errors.append(f"ASCII '{ch}' width={w} (expected {en_width})")

    box_widths: dict[str, int | None] = {}
    for ch in BOX_SAMPLES:
        gn = cmap.get(ord(ch))
        w = hmtx[gn][0] if gn else None
        box_widths[ch] = w
        if w != en_width:
            errors.append(f"Box '{ch}' width={w} (expected {en_width})")

    # Check ALL U+2500-U+257F box drawing codepoints
    bad_box = []
    for cp in range(0x2500, 0x2580):
        gn = cmap.get(cp)
        if gn is not None and hmtx[gn][0] != en_width:
            bad_box.append((f"U+{cp:04X}", hmtx[gn][0]))
    if bad_box:
        errors.append(f"Box drawing chars with non-1x width: {bad_box[:5]}")

    # Check CJK samples
    cjk_widths: dict[str, int | None] = {}
    for ch in CJK_SAMPLES:
        gn = cmap.get(ord(ch))
        w = hmtx[gn][0] if gn else None
        cjk_widths[ch] = w
        if w != cn_width:
            errors.append(f"CJK '{ch}' width={w} (expected {cn_width})")

    # Check PUA Nerd Font samples + FULL PUA sweep (width + single-cell bbox)
    pua_sample_widths: dict[str, int | None] = {}
    for cp in PUA_SAMPLES:
        gn = cmap.get(cp)
        w = hmtx[gn][0] if gn else None
        pua_sample_widths[f"U+{cp:04X}"] = w
        if w != en_width:
            errors.append(f"PUA sample U+{cp:04X} width={w} (expected {en_width})")

    pua_total = 0
    pua_bad_width = 0
    pua_overflow = 0
    for cp, gn in cmap.items():
        if not in_ranges(cp, PUA_RANGES):
            continue
        pua_total += 1
        if hmtx[gn][0] != en_width:
            pua_bad_width += 1
        if not in_ranges(cp, POWERLINE_RANGES):
            bounds = glyph_x_bounds(glyf, gn)
            if bounds is not None:
                x_min, x_max = bounds
                if x_min < -20 or x_max > en_width + 20:
                    pua_overflow += 1

    if pua_bad_width > 0:
        errors.append(f"{pua_bad_width}/{pua_total} PUA icons do not have width={en_width}")
    if pua_overflow > 0:
        errors.append(f"{pua_overflow}/{pua_total} non-Powerline PUA icons overflow single cell [0,{en_width}]")

    # 5. Hinting tables & hinted glyph count
    has_fpgm = "fpgm" in font
    has_prep = "prep" in font
    has_cvt = "cvt " in font
    hinted_glyphs = 0
    for gn in font.getGlyphOrder():
        if glyph_has_instructions(glyf, gn):
            hinted_glyphs += 1

    if expected_hinted:
        if not (has_fpgm and has_prep and has_cvt):
            errors.append(
                f"Hinted font missing tables: fpgm={has_fpgm}, prep={has_prep}, cvt={has_cvt}"
            )
        if hinted_glyphs < 1500:
            errors.append(f"Hinted font has too few hinted glyphs: {hinted_glyphs}")
    else:
        if has_fpgm or has_prep or has_cvt or hinted_glyphs > 0:
            errors.append(
                f"Unhinted font has residual hinting: fpgm={has_fpgm}, prep={has_prep}, "
                f"cvt={has_cvt}, glyphs={hinted_glyphs}"
            )

    return {
        "id1": id1,
        "id2": id2,
        "id4": id4,
        "id6": id6,
        "id16": id16,
        "id17": id17,
        "en_width": en_width,
        "cn_width": cn_width,
        "ascii_ok": all(w == en_width for w in ascii_widths.values()),
        "box_ok": all(w == en_width for w in box_widths.values()) and not bad_box,
        "cjk_ok": all(w == cn_width for w in cjk_widths.values()),
        "pua_total": pua_total,
        "pua_bad_width": pua_bad_width,
        "pua_overflow": pua_overflow,
        "pua_samples": pua_sample_widths,
        "has_calt": has_calt,
        "is_fixed": is_fixed,
        "panose_prop": panose_prop,
        "has_fpgm": has_fpgm,
        "has_prep": has_prep,
        "has_cvt": has_cvt,
        "hinted_glyphs": hinted_glyphs,
        "errors": errors,
    }


def verify_release_checksums(dist_dir: Path) -> list[str]:
    errors: list[str] = []
    release_dir = dist_dir / "release"
    sums_file = release_dir / "SHA256SUMS.txt"
    expected_zips = [
        "LuoyuBlend-Unhinted-TTC.zip",
        "LuoyuBlend-Hinted-TTC.zip",
        "LuoyuBlend-Unhinted-TTF.zip",
        "LuoyuBlend-Hinted-TTF.zip",
    ]
    for z in expected_zips:
        if not (release_dir / z).exists():
            errors.append(f"Missing release zip: {z}")
    if not sums_file.exists():
        errors.append("Missing dist/release/SHA256SUMS.txt")
        return errors

    for line in sums_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected_hash, filename = line.split(None, 1)
        filename = filename.strip()
        candidate = release_dir / filename
        if not candidate.exists():
            candidate = dist_dir / filename
        if not candidate.exists():
            errors.append(f"SHA256SUMS target missing: {filename}")
            continue
        actual_hash = sha256_file(candidate)
        if actual_hash != expected_hash:
            errors.append(f"SHA256 mismatch for {filename}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify built Luoyu Blend TTC/Release fonts")
    parser.add_argument("--dist-dir", type=Path, default=DEFAULT_DIST_DIR)
    args = parser.parse_args()
    dist_dir: Path = args.dist_dir

    ttc_specs = [
        (dist_dir / "LuoyuBlend-Unhinted.ttc", False),
        (dist_dir / "LuoyuBlend-Hinted.ttc", True),
    ]

    all_rows: list[dict[str, Any]] = []
    global_errors: list[str] = []

    seen_id4: set[str] = set()
    seen_id6: set[str] = set()
    seen_gdi: set[tuple[str, str]] = set()
    seen_typo: set[tuple[str, str]] = set()

    for ttc_path, expected_hinted in ttc_specs:
        if not ttc_path.exists():
            print(f"ERROR: Missing TTC file: {ttc_path}", file=sys.stderr)
            sys.exit(1)

        ttc = TTCollection(str(ttc_path), lazy=True)
        if len(ttc.fonts) != 12:
            global_errors.append(
                f"{ttc_path.name}: expected 12 subfonts, found {len(ttc.fonts)}"
            )

        try:
            for idx, font in enumerate(ttc.fonts):
                row = verify_subfont(font, expected_hinted)
                row["ttc"] = ttc_path.name
                row["index"] = idx
                all_rows.append(row)

                # Uniqueness checks across all 24 subfonts
                if row["id4"] in seen_id4:
                    row["errors"].append(f"Duplicate Full Name (ID 4): {row['id4']}")
                seen_id4.add(row["id4"])

                if row["id6"] in seen_id6:
                    row["errors"].append(f"Duplicate PostScript Name (ID 6): {row['id6']}")
                seen_id6.add(row["id6"])

                gdi_key = (row["id1"], row["id2"])
                if gdi_key in seen_gdi:
                    row["errors"].append(f"Duplicate GDI (ID 1, ID 2): {gdi_key}")
                seen_gdi.add(gdi_key)

                typo_key = (row["id16"], row["id17"])
                if typo_key in seen_typo:
                    row["errors"].append(f"Duplicate Typographic (ID 16, ID 17): {typo_key}")
                seen_typo.add(typo_key)
        finally:
            ttc.close()

    if len(all_rows) != 24:
        global_errors.append(f"Expected 24 total subfonts, found {len(all_rows)}")

    global_errors.extend(verify_release_checksums(dist_dir))

    # Print structured verification report
    header = (
        f"{'PostScript Name (ID 6)':<34} | {'ID 1 (GDI Family)':<29} | {'ID 2':<11} | "
        f"{'EN:CN':<9} | {'NFMono (w/ovf)':<14} | {'calt':<4} | {'fix/p9':<6} | "
        f"{'Hint Tables':<13} | {'HintGl':>6} | {'Status'}"
    )
    sep = "-" * len(header)
    print("\n" + sep)
    print("LUOYU BLEND AUTOMATED VERIFICATION REPORT (24 SUBFONTS FROM 2 TTCs)")
    print(sep)
    print(header)
    print(sep)

    total_failures = len(global_errors)
    for r in all_rows:
        hint_str = ",".join(
            tag
            for tag, present in (
                ("fpgm", r["has_fpgm"]),
                ("prep", r["has_prep"]),
                ("cvt", r["has_cvt"]),
            )
            if present
        ) or "none"
        nf_str = f"{r['en_width']} ({r['pua_bad_width']}/{r['pua_overflow']})"
        ratio_str = f"{r['en_width']}:{r['cn_width']}"
        fix_str = f"{r['is_fixed']}/{r['panose_prop']}"
        status = "PASS" if not r["errors"] else f"FAIL({len(r['errors'])})"
        if r["errors"]:
            total_failures += len(r["errors"])
        print(
            f"{r['id6']:<34} | {r['id1']:<29} | {r['id2']:<11} | "
            f"{ratio_str:<9} | {nf_str:<14} | {('OK' if r['has_calt'] else 'NO'):<4} | "
            f"{fix_str:<6} | {hint_str:<13} | {r['hinted_glyphs']:>6} | {status}"
        )

    print(sep)

    # Print Hinting vs Unhinted summary
    unhinted_rows = [r for r in all_rows if r["ttc"] == "LuoyuBlend-Unhinted.ttc"]
    hinted_rows = [r for r in all_rows if r["ttc"] == "LuoyuBlend-Hinted.ttc"]
    print("\nHinting Comparison Summary:")
    print(
        f"  Unhinted TTC ({len(unhinted_rows)} subfonts): "
        f"fpgm/prep/cvt = 0/12 | hinted glyphs = "
        f"{min(r['hinted_glyphs'] for r in unhinted_rows)}..{max(r['hinted_glyphs'] for r in unhinted_rows)}"
    )
    print(
        f"  Hinted TTC   ({len(hinted_rows)} subfonts): "
        f"fpgm/prep/cvt = {sum(1 for r in hinted_rows if r['has_fpgm'] and r['has_prep'] and r['has_cvt'])}/12 | "
        f"hinted glyphs = "
        f"{min(r['hinted_glyphs'] for r in hinted_rows)}..{max(r['hinted_glyphs'] for r in hinted_rows)}"
    )

    # Print NFMono sample summary
    print("\nNFMono PUA Sample Widths (U+E0B0, U+E0A0, U+F015, U+E73C, U+F120):")
    for fam in EXPECTED_FAMILIES:
        rep = next((r for r in all_rows if r["id16"] == fam and r["id17"] == "Regular"), None)
        if rep:
            samp = ", ".join(f"{k}={v}" for k, v in rep["pua_samples"].items())
            print(f"  {fam:<25} ({rep['pua_total']} PUA glyphs, bad_w={rep['pua_bad_width']}, ovf={rep['pua_overflow']}): {samp}")

    if global_errors:
        print("\nGLOBAL ERRORS:", file=sys.stderr)
        for e in global_errors:
            print(f"  - {e}", file=sys.stderr)

    for r in all_rows:
        if r["errors"]:
            print(f"\nERRORS in {r['id6']}:", file=sys.stderr)
            for e in r["errors"]:
                print(f"  - {e}", file=sys.stderr)

    if total_failures > 0:
        print(f"\nVERIFICATION FAILED ({total_failures} errors).", file=sys.stderr)
        sys.exit(1)

    print("\nALL 24 SUBFONTS & RELEASE CHECKSUMS PASSED 100% OF ASSERTIONS!")


if __name__ == "__main__":
    main()
