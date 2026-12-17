#!/usr/bin/env python3
"""Build all 4 Luoyu Blend font families (24 static TTFs), 2 TTC collections,
and GitHub Release zip archives with SHA256SUMS.txt.

Usage:
    uv run python scripts/build_all.py
    uv run python scripts/build_all.py --workers 6
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import os
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import yaml
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTCollection, TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.tables.ttProgram import Program

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIGS_DIR = ROOT_DIR / "configs"
DEFAULT_FONTS_DIR = ROOT_DIR / "fonts"
DEFAULT_DIST_DIR = ROOT_DIR / "dist"

CONFIG_FILES = [
    "luoyu-blend-unhinted.yaml",
    "luoyu-blend-slim-unhinted.yaml",
    "luoyu-blend-hinted.yaml",
    "luoyu-blend-slim-hinted.yaml",
]

# Fullwidth CJK Unicode ranges (explicitly excludes Box Drawing U+2500-U+257F
# and Halfwidth Katakana/Forms U+FF61-U+FFDC, U+FFE8-U+FFEE)
CJK_FULLWIDTH_RANGES: tuple[tuple[int, int], ...] = (
    (0x2E80, 0x2EFF),    # CJK Radicals Supplement
    (0x2F00, 0x2FDF),    # Kangxi Radicals
    (0x3000, 0x303F),    # CJK Symbols and Punctuation
    (0x3040, 0x309F),    # Hiragana
    (0x30A0, 0x30FF),    # Katakana
    (0x3100, 0x312F),    # Bopomofo
    (0x31A0, 0x31BF),    # Bopomofo Extended
    (0x31C0, 0x31EF),    # CJK Strokes
    (0x31F0, 0x31FF),    # Katakana Phonetic Extensions
    (0x3200, 0x32FF),    # Enclosed CJK Letters and Months
    (0x3300, 0x33FF),    # CJK Compatibility
    (0x3400, 0x4DBF),    # CJK Unified Ideographs Extension A
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
    (0xFE10, 0xFE1F),    # Vertical Forms
    (0xFE30, 0xFE4F),    # CJK Compatibility Forms
    (0xFE50, 0xFE6F),    # Small Form Variants
    (0xFF00, 0xFF60),    # Fullwidth ASCII Variants & Fullwidth Brackets
    (0xFFE0, 0xFFE6),    # Fullwidth Symbol Variants
    (0x20000, 0x2A6DF),  # CJK Unified Ideographs Extension B
    (0x2A700, 0x2B73F),  # CJK Unified Ideographs Extension C
    (0x2B740, 0x2B81F),  # CJK Unified Ideographs Extension D
    (0x2B820, 0x2CEAF),  # CJK Unified Ideographs Extension E
    (0x2CEB0, 0x2EBEF),  # CJK Unified Ideographs Extension F
    (0x30000, 0x3134F),  # CJK Unified Ideographs Extension G
)

CJK_HALFWIDTH_RANGES: tuple[tuple[int, int], ...] = (
    (0xFF61, 0xFFDC),    # Halfwidth CJK Punctuation / Katakana / Hangul
    (0xFFE8, 0xFFEE),    # Halfwidth Symbol Variants
)

BOX_DRAWING_RANGE = (0x2500, 0x257F)

PUA_RANGES: tuple[tuple[int, int], ...] = (
    (0xE000, 0xF8FF),
    (0xF0000, 0xFFFFD),
)

# Powerline & seamless bar glyphs that must preserve full line-height vertical bounds
POWERLINE_RANGES: tuple[tuple[int, int], ...] = (
    (0xE0A0, 0xE0DF),
    (0xEE00, 0xEE0B),
)

LEFT_PUNCTUATION = {
    0x3008, 0x300A, 0x300C, 0x300E, 0x3010,
    0x3014, 0x3016, 0x3018, 0x301A,
    0xFF08, 0xFF3B, 0xFF5B,
}

RIGHT_PUNCTUATION = {
    0x3009, 0x300B, 0x300D, 0x300F, 0x3011,
    0x3015, 0x3017, 0x3019, 0x301B,
    0xFF09, 0xFF3D, 0xFF5D,
}

STYLE_SPECS: dict[str, dict[str, Any]] = {
    "Regular": {
        "gdi_family_suffix": "",
        "gdi_subfamily": "Regular",
        "typo_subfamily": "Regular",
        "full_suffix": "Regular",
        "weight_class": 400,
        "fs_selection": 0x00C0,  # USE_TYPO_METRICS | REGULAR
        "mac_style": 0x0000,
        "cn_key": "cn_regular",
    },
    "Italic": {
        "gdi_family_suffix": "",
        "gdi_subfamily": "Italic",
        "typo_subfamily": "Italic",
        "full_suffix": "Italic",
        "weight_class": 400,
        "fs_selection": 0x0081,  # USE_TYPO_METRICS | ITALIC
        "mac_style": 0x0002,
        "cn_key": "cn_regular",
    },
    "Medium": {
        "gdi_family_suffix": " Medium",
        "gdi_subfamily": "Regular",
        "typo_subfamily": "Medium",
        "full_suffix": "Medium",
        "weight_class": 500,
        "fs_selection": 0x00C0,  # USE_TYPO_METRICS | REGULAR (Windows GDI 4-style)
        "mac_style": 0x0000,
        "cn_key": "cn_medium",
    },
    "MediumItalic": {
        "gdi_family_suffix": " Medium",
        "gdi_subfamily": "Italic",
        "typo_subfamily": "Medium Italic",
        "full_suffix": "Medium Italic",
        "weight_class": 500,
        "fs_selection": 0x0081,  # USE_TYPO_METRICS | ITALIC (Windows GDI 4-style)
        "mac_style": 0x0002,
        "cn_key": "cn_medium",
    },
    "Bold": {
        "gdi_family_suffix": "",
        "gdi_subfamily": "Bold",
        "typo_subfamily": "Bold",
        "full_suffix": "Bold",
        "weight_class": 700,
        "fs_selection": 0x00A0,  # USE_TYPO_METRICS | BOLD
        "mac_style": 0x0001,
        "cn_key": "cn_bold",
    },
    "BoldItalic": {
        "gdi_family_suffix": "",
        "gdi_subfamily": "Bold Italic",
        "typo_subfamily": "Bold Italic",
        "full_suffix": "Bold Italic",
        "weight_class": 700,
        "fs_selection": 0x00A1,  # USE_TYPO_METRICS | BOLD | ITALIC
        "mac_style": 0x0003,
        "cn_key": "cn_bold",
    },
}

COPYRIGHT_NOTICE = (
    "Copyright (c) 2026 Luoyu (Luoyu Blend); "
    "Copyright (c) 2021-2026 subframe7536 (Maple Mono); "
    "Copyright (c) 2021-2026 LXGW (LXGW WenKai & LXGW ZhenKai); "
    "Copyright (c) 2020 Fontworks Inc. (Klee One); "
    "Copyright (c) 2014-2026 Ryan L McIntyre (Nerd Fonts)."
)

OFL_LICENSE_DESC = (
    "This Font Software is licensed under the SIL Open Font License, Version 1.1. "
    "This license is available with a FAQ at: https://scripts.sil.org/OFL"
)

OFL_LICENSE_URL = "https://scripts.sil.org/OFL"


def in_ranges(cp: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    for start, end in ranges:
        if start <= cp <= end:
            return True
    return False


def clear_glyph_program(glyph: Any) -> None:
    if hasattr(glyph, "program"):
        p = Program()
        p.fromBytecode(b"")
        glyph.program = p


def strip_all_hinting(font: TTFont) -> None:
    """Remove all TrueType hinting tables and per-glyph bytecode instructions."""
    for tag in ("fpgm", "prep", "cvt ", "hdmx", "LTSH", "VDMX"):
        if tag in font:
            del font[tag]
    if "glyf" in font:
        glyf = font["glyf"]
        for gn in font.getGlyphOrder():
            g = glyf[gn]
            if hasattr(g, "program") and g.program and len(g.program.getBytecode()) > 0:
                clear_glyph_program(g)


def normalize_pua_nfmono(font: TTFont, en_width: int) -> dict[str, int]:
    """Enforce strict single-cell NFMono (1 x en_width) on all PUA Nerd Font glyphs.

    - Advance width is strictly locked to en_width for every PUA glyph.
    - Powerline symbols keep their exact vertical bounds (seamless line-height).
    - Overflowing non-Powerline NF icons (e.g., from MapleMono-NF) are uniformly
      scaled and centered to fit cleanly inside [0, en_width] with zero clipping.
    - Only glyphs whose outlines are modified have their glyph bytecode cleared;
      untouched hinted Latin/ASCII/Powerline glyphs preserve hinting intact.
    """
    cmap = font["cmap"].getBestCmap() or {}
    glyf = font["glyf"]
    hmtx = font["hmtx"]

    # Map glyph_name -> representative PUA codepoint
    pua_glyphs: dict[str, int] = {}
    for cp, gn in cmap.items():
        if in_ranges(cp, PUA_RANGES):
            # Prefer non-Powerline only if not already marked Powerline
            if gn not in pua_glyphs or in_ranges(cp, POWERLINE_RANGES):
                pua_glyphs[gn] = cp

    target_max_w = en_width * 0.96
    min_y_limit = -250
    max_y_limit = 960
    max_h_limit = max_y_limit - min_y_limit

    scaled_count = 0
    width_fixed_count = 0
    powerline_count = 0

    for gn, cp in pua_glyphs.items():
        if gn not in glyf.glyphs:
            continue
        glyph = glyf[gn]
        orig_w, orig_lsb = hmtx[gn]
        is_powerline = in_ranges(cp, POWERLINE_RANGES)

        if glyph.numberOfContours == 0:
            if orig_w != en_width:
                hmtx[gn] = (en_width, 0)
                width_fixed_count += 1
            continue

        glyph.recalcBounds(glyf)
        if glyph.xMin is None or glyph.xMax is None:
            hmtx[gn] = (en_width, 0)
            continue

        gw = glyph.xMax - glyph.xMin
        gh = glyph.yMax - glyph.yMin

        if is_powerline:
            powerline_count += 1
            # Powerline glyphs may intentionally bleed slightly (e.g. -40..600)
            # to avoid hairline gaps. Only clamp if truly double-width (> en_width + 100).
            if gw > en_width + 100 and hasattr(glyph, "coordinates"):
                sx = en_width / gw
                # Keep vertical bounds untouched for seamless Powerline height
                coords = glyph.coordinates
                new_coords = [(int(round((x - glyph.xMin) * sx)), int(round(y))) for x, y in coords]
                glyph.coordinates = GlyphCoordinates(new_coords)
                clear_glyph_program(glyph)
                glyph.recalcBounds(glyf)
                hmtx[gn] = (en_width, int(glyph.xMin))
                scaled_count += 1
            elif orig_w != en_width:
                hmtx[gn] = (en_width, int(glyph.xMin))
                width_fixed_count += 1
            continue

        needs_fit = (
            glyph.xMin < -16
            or glyph.xMax > en_width + 16
            or gw > en_width
        )

        if needs_fit and not glyph.isComposite() and hasattr(glyph, "coordinates"):
            scale = 1.0
            if gw > target_max_w and gw > 0:
                scale = min(scale, target_max_w / gw)
            if gh > max_h_limit and gh > 0:
                scale = min(scale, max_h_limit / gh)

            old_cx = (glyph.xMin + glyph.xMax) / 2.0
            old_cy = (glyph.yMin + glyph.yMax) / 2.0

            new_cx = en_width / 2.0
            # Keep vertical center close to original (or clamped safely inside cell)
            new_cy = old_cy
            half_new_h = (gh * scale) / 2.0
            if new_cy + half_new_h > max_y_limit:
                new_cy = max_y_limit - half_new_h
            if new_cy - half_new_h < min_y_limit:
                new_cy = min_y_limit + half_new_h

            new_coords = [
                (
                    int(round((x - old_cx) * scale + new_cx)),
                    int(round((y - old_cy) * scale + new_cy)),
                )
                for x, y in glyph.coordinates
            ]
            glyph.coordinates = GlyphCoordinates(new_coords)
            clear_glyph_program(glyph)
            glyph.recalcBounds(glyf)
            hmtx[gn] = (en_width, int(glyph.xMin))
            scaled_count += 1
        elif orig_w != en_width:
            hmtx[gn] = (en_width, int(glyph.xMin))
            width_fixed_count += 1

    return {
        "total_pua": len(pua_glyphs),
        "powerline": powerline_count,
        "scaled_to_single_cell": scaled_count,
        "width_fixed": width_fixed_count,
    }


def extract_scaled_glyph(
    cn_font: TTFont,
    cn_glyph_set: Any,
    glyph_name: str,
    scale: float,
) -> Any:
    """Copy a glyph from cn_font into a clean simple glyf glyph scaled by `scale`.

    Composite glyphs are decomposed via TTGlyphPen + TransformPen so zero
    dangling component references enter the target font. Any TrueType bytecode
    from cn_font is stripped so it cannot conflict with base_font's fpgm/cvt.
    """
    cn_glyf = cn_font["glyf"]
    src_glyph = cn_glyf[glyph_name]

    if src_glyph.numberOfContours == 0:
        empty = copy.deepcopy(src_glyph)
        clear_glyph_program(empty)
        return empty

    if src_glyph.isComposite():
        rec = DecomposingRecordingPen(cn_glyph_set)
        cn_glyph_set[glyph_name].draw(rec)
        pen = TTGlyphPen(None)
        tpen = TransformPen(pen, (scale, 0, 0, scale, 0, 0))
        rec.replay(tpen)
        new_glyph = pen.glyph()
        clear_glyph_program(new_glyph)
        return new_glyph

    new_glyph = copy.deepcopy(src_glyph)
    clear_glyph_program(new_glyph)
    if hasattr(new_glyph, "coordinates") and len(new_glyph.coordinates) > 0:
        new_coords = [
            (int(round(x * scale)), int(round(y * scale)))
            for x, y in new_glyph.coordinates
        ]
        new_glyph.coordinates = GlyphCoordinates(new_coords)
    return new_glyph


def align_cjk_glyph(
    glyph: Any,
    glyf_table: Any,
    cp: int,
    target_width: int,
    is_halfwidth: bool,
    orig_scaled_lsb: int,
) -> int:
    """Horizontally align a scaled CJK glyph inside `target_width` and return its LSB."""
    if glyph.numberOfContours == 0:
        return 0

    glyph.recalcBounds(glyf_table)
    if glyph.xMin is None or glyph.xMax is None:
        return orig_scaled_lsb

    gw = glyph.xMax - glyph.xMin

    if is_halfwidth:
        ideal_lsb = (target_width - gw) // 2
    elif cp in LEFT_PUNCTUATION:
        # Opening brackets/quotes align toward the right edge (with subtle breathing margin)
        margin = max(0, int(round(target_width * 0.04)))
        ideal_lsb = max(0, target_width - gw - margin)
    elif cp in RIGHT_PUNCTUATION:
        # Closing brackets/quotes align toward the left edge
        margin = max(0, int(round(target_width * 0.04)))
        ideal_lsb = min(margin, max(0, target_width - gw))
    elif gw > target_width // 2:
        # Standard fullwidth ideographs & wide symbols: center cleanly in cn_width
        ideal_lsb = (target_width - gw) // 2
    else:
        # Narrow punctuation (like ， 。 、 ： ；): keep natural left-aligned position
        # unless it overflows the cell.
        ideal_lsb = max(0, min(orig_scaled_lsb, target_width - gw))

    delta_x = int(round(ideal_lsb - glyph.xMin))
    if abs(delta_x) > 0 and hasattr(glyph, "coordinates"):
        glyph.coordinates.translate((delta_x, 0))
        glyph.recalcBounds(glyf_table)

    return int(glyph.xMin)


def ensure_format12_cmap(font: TTFont) -> None:
    """Ensure format 12 (full Unicode) cmap subtables exist for non-BMP CJK & PUA."""
    cmap_table = font["cmap"]
    best = cmap_table.getBestCmap() or {}

    has_win_f12 = any(
        t.platformID == 3 and t.platEncID == 10 and t.format == 12
        for t in cmap_table.tables
    )
    if not has_win_f12:
        sub = CmapSubtable.newSubtable(12)
        sub.platformID = 3
        sub.platEncID = 10
        sub.language = 0
        sub.cmap = dict(best)
        cmap_table.tables.append(sub)

    has_uni_f12 = any(
        t.platformID == 0 and t.platEncID == 4 and t.format == 12
        for t in cmap_table.tables
    )
    if not has_uni_f12:
        sub = CmapSubtable.newSubtable(12)
        sub.platformID = 0
        sub.platEncID = 4
        sub.language = 0
        sub.cmap = dict(best)
        cmap_table.tables.append(sub)


def merge_cjk_from_source(
    base_font: TTFont,
    cn_font_path: Path,
    en_width: int,
    cn_width: int,
    visual_scale: float,
    prefix: str,
) -> int:
    """Merge missing CJK glyphs from `cn_font_path` into `base_font`.

    Never overwrites any codepoint already present in `base_font` (protecting
    ASCII, Latin, Box Drawing U+2500-U+257F, and Nerd Font PUA).
    """
    cn_font = TTFont(str(cn_font_path))
    try:
        base_cmap = base_font["cmap"].getBestCmap() or {}
        cn_cmap = cn_font["cmap"].getBestCmap() or {}
        base_glyf = base_font["glyf"]
        base_hmtx = base_font["hmtx"]
        cn_glyf = cn_font["glyf"]
        cn_hmtx = cn_font["hmtx"]
        cn_glyph_set = cn_font.getGlyphSet()

        base_upm = base_font["head"].unitsPerEm
        cn_upm = cn_font["head"].unitsPerEm
        upm_scale = base_upm / cn_upm
        fullwidth_scale = upm_scale * visual_scale

        # Collect eligible CJK codepoints not already mapped in base_font
        cp_to_src_gn: dict[int, tuple[str, bool]] = {}
        for cp, src_gn in cn_cmap.items():
            if cp in base_cmap:
                continue
            if BOX_DRAWING_RANGE[0] <= cp <= BOX_DRAWING_RANGE[1]:
                continue
            if in_ranges(cp, PUA_RANGES):
                continue
            if src_gn not in cn_glyf.glyphs:
                continue

            if in_ranges(cp, CJK_FULLWIDTH_RANGES):
                cp_to_src_gn[cp] = (src_gn, False)
            elif in_ranges(cp, CJK_HALFWIDTH_RANGES):
                cp_to_src_gn[cp] = (src_gn, True)

        if not cp_to_src_gn:
            return 0

        existing_glyphs = set(base_font.getGlyphOrder())
        src_to_new_gn: dict[tuple[str, bool], str] = {}
        new_glyph_names: list[str] = []
        new_cmap_entries: dict[int, str] = {}

        # Sort deterministically by codepoint for reproducible builds & TTC table sharing
        for cp in sorted(cp_to_src_gn.keys()):
            src_gn, is_halfwidth = cp_to_src_gn[cp]
            key = (src_gn, is_halfwidth)
            if key in src_to_new_gn:
                new_cmap_entries[cp] = src_to_new_gn[key]
                continue

            new_gn = f"{prefix}.{src_gn}"
            if new_gn in existing_glyphs:
                new_gn = f"{prefix}.u{cp:04X}"
            existing_glyphs.add(new_gn)

            scale = upm_scale if is_halfwidth else fullwidth_scale
            target_width = en_width if is_halfwidth else cn_width

            glyph = extract_scaled_glyph(cn_font, cn_glyph_set, src_gn, scale)
            base_glyf.glyphs[new_gn] = glyph

            _, orig_lsb = cn_hmtx[src_gn]
            orig_scaled_lsb = int(round(orig_lsb * scale))
            final_lsb = align_cjk_glyph(
                glyph, base_glyf, cp, target_width, is_halfwidth, orig_scaled_lsb
            )
            base_hmtx.metrics[new_gn] = (target_width, final_lsb)

            src_to_new_gn[key] = new_gn
            new_glyph_names.append(new_gn)
            new_cmap_entries[cp] = new_gn

        # Update glyph order & maxp
        updated_order = base_font.getGlyphOrder() + new_glyph_names
        if len(updated_order) > 65535:
            raise RuntimeError(
                f"Glyph count {len(updated_order)} exceeds TrueType 65535 limit!"
            )
        base_font.setGlyphOrder(updated_order)
        base_font["maxp"].numGlyphs = len(updated_order)

        # Ensure format 12 tables exist before writing non-BMP mappings
        ensure_format12_cmap(base_font)

        # Update all Unicode cmap subtables
        for table in base_font["cmap"].tables:
            if (table.platformID == 3 and table.platEncID in (1, 10)) or table.platformID == 0:
                for cp, gn in new_cmap_entries.items():
                    if table.format == 4 and cp > 0xFFFF:
                        continue
                    if cp not in table.cmap:
                        table.cmap[cp] = gn

        # Update hhea metrics
        if "hhea" in base_font:
            base_font["hhea"].advanceWidthMax = max(
                base_font["hhea"].advanceWidthMax, cn_width
            )
            base_font["hhea"].numberOfHMetrics = len(base_hmtx.metrics)

        # Merge OS/2 Unicode & Code Page ranges (incl. CP936 GBK)
        if "OS/2" in base_font and "OS/2" in cn_font:
            t_os2 = base_font["OS/2"]
            s_os2 = cn_font["OS/2"]
            for attr in (
                "ulUnicodeRange1",
                "ulUnicodeRange2",
                "ulUnicodeRange3",
                "ulUnicodeRange4",
                "ulCodePageRange1",
                "ulCodePageRange2",
            ):
                if hasattr(t_os2, attr) and hasattr(s_os2, attr):
                    setattr(t_os2, attr, getattr(t_os2, attr) | getattr(s_os2, attr))
            # Ensure CP936 Simplified Chinese bit (bit 18) is set
            if hasattr(t_os2, "ulCodePageRange1"):
                t_os2.ulCodePageRange1 |= 1 << 18

        return len(new_glyph_names)
    finally:
        cn_font.close()


def enforce_box_drawing_widths(font: TTFont, en_width: int) -> int:
    """Verify all U+2500-U+257F box drawing chars are strictly 1 x en_width."""
    cmap = font["cmap"].getBestCmap() or {}
    hmtx = font["hmtx"]
    count = 0
    for cp in range(BOX_DRAWING_RANGE[0], BOX_DRAWING_RANGE[1] + 1):
        gn = cmap.get(cp)
        if gn is None:
            continue
        w, lsb = hmtx[gn]
        if w != en_width:
            hmtx[gn] = (en_width, lsb)
        count += 1
    return count


def write_compliant_metadata(
    font: TTFont,
    family_name: str,
    ps_prefix: str,
    style: str,
    version: str,
    description: str,
    url: str,
    vendor_id: str,
    en_width: int,
) -> None:
    """Write pure ASCII Windows GDI-compatible name table, OS/2, head, and post flags."""
    spec = STYLE_SPECS[style]
    gdi_family = f"{family_name}{spec['gdi_family_suffix']}"
    gdi_subfamily = spec["gdi_subfamily"]
    typo_family = family_name
    typo_subfamily = spec["typo_subfamily"]
    full_name = f"{family_name} {spec['full_suffix']}"
    ps_name = f"{ps_prefix}-{style}"
    version_str = f"Version {version}"
    unique_id = f"{version_str};{vendor_id};{ps_name}"

    if len(ps_name.encode("ascii")) > 63 or " " in ps_name:
        raise ValueError(f"Invalid PostScript name: {ps_name}")

    entries: dict[int, str] = {
        0: COPYRIGHT_NOTICE,
        1: gdi_family,
        2: gdi_subfamily,
        3: unique_id,
        4: full_name,
        5: version_str,
        6: ps_name,
        8: "Luoyu",
        9: "Luoyu (merging Maple Mono & LXGW WenKai / ZhenKai)",
        10: description,
        11: url,
        12: url,
        13: OFL_LICENSE_DESC,
        14: OFL_LICENSE_URL,
        16: typo_family,
        17: typo_subfamily,
    }

    # Validate strict ASCII compliance across all name strings
    for nid, val in entries.items():
        if not val.isascii():
            raise ValueError(f"Non-ASCII character in nameID {nid}: {val!r}")

    # Clear all previous name records to eliminate any leftover upstream names
    name_table = font["name"]
    name_table.names = []

    for nid, val in sorted(entries.items()):
        # Windows Unicode BMP (English US 0x0409)
        name_table.setName(val, nameID=nid, platformID=3, platEncID=1, langID=0x0409)
        # macOS Roman (English 0x0000)
        name_table.setName(val, nameID=nid, platformID=1, platEncID=0, langID=0x0000)

    # Update OS/2 table
    os2 = font["OS/2"]
    os2.usWeightClass = spec["weight_class"]
    os2.fsSelection = spec["fs_selection"]
    os2.achVendID = (vendor_id[:4]).ljust(4)
    os2.panose.bProportion = 9  # Monospaced
    os2.xAvgCharWidth = en_width

    # Update head table
    head = font["head"]
    head.macStyle = spec["mac_style"]
    try:
        head.fontRevision = float(version)
    except ValueError:
        head.fontRevision = 1.0

    # Update post table
    post = font["post"]
    post.isFixedPitch = 1


def build_single_ttf(task: dict[str, Any]) -> dict[str, Any]:
    """Worker function to build one static TTF file."""
    t0 = time.monotonic()
    cfg = task["config"]
    style: str = task["style"]
    fonts_dir = Path(task["fonts_dir"])
    out_path = Path(task["out_path"])

    fcfg = cfg["font"]
    mcfg = cfg["metrics"]
    scfg = cfg["sources"]

    en_width = int(mcfg["en_width"])
    cn_width = int(mcfg["cn_width"])
    visual_scale = float(mcfg["visual_scale"])
    hinted = bool(fcfg["hinted"])

    en_font_path = fonts_dir / "maple" / scfg["maple_slot"] / f"{style}.ttf"
    if not en_font_path.exists():
        raise FileNotFoundError(f"Missing Maple Mono source: {en_font_path}")

    spec = STYLE_SPECS[style]
    primary_cn_path = fonts_dir / scfg[spec["cn_key"]]
    fallback_cn_path = fonts_dir / scfg["cn_regular"]
    if not primary_cn_path.exists():
        raise FileNotFoundError(f"Missing CJK source: {primary_cn_path}")

    font = TTFont(str(en_font_path))
    try:
        if "fvar" in font:
            raise RuntimeError(f"Variable font forbidden: {en_font_path}")
        if font["head"].unitsPerEm != int(mcfg["upm"]):
            raise RuntimeError(
                f"Unexpected UPM {font['head'].unitsPerEm} != {mcfg['upm']} in {en_font_path}"
            )

        # 1. Handle Hinting mode
        if not hinted:
            strip_all_hinting(font)
        else:
            missing_hint = [t for t in ("fpgm", "prep", "cvt ") if t not in font]
            if missing_hint:
                raise RuntimeError(
                    f"Hinted source {en_font_path} is missing tables: {missing_hint}"
                )

        # 2. Enforce strict single-cell NFMono (1 x en_width) on all PUA icons
        pua_stats = normalize_pua_nfmono(font, en_width)

        # 3. Merge primary CJK source
        cn_added = merge_cjk_from_source(
            font, primary_cn_path, en_width, cn_width, visual_scale, prefix="cn"
        )

        # 4. For Bold/BoldItalic (ZhenKai), fallback missing rare CJK glyphs to WenKai Screen
        cn_fallback_added = 0
        if primary_cn_path != fallback_cn_path and fallback_cn_path.exists():
            cn_fallback_added = merge_cjk_from_source(
                font, fallback_cn_path, en_width, cn_width, visual_scale, prefix="cnfb"
            )

        # 5. Lock box drawing characters U+2500-U+257F to 1 x en_width
        box_count = enforce_box_drawing_widths(font, en_width)

        # 6. Write pure ASCII Windows GDI + OFL compliant metadata
        write_compliant_metadata(
            font=font,
            family_name=fcfg["family_name"],
            ps_prefix=fcfg["ps_prefix"],
            style=style,
            version=str(fcfg["version"]),
            description=fcfg["description"],
            url=fcfg["url"],
            vendor_id=fcfg.get("vendor_id", "LUOY"),
            en_width=en_width,
        )

        # 7. Save static TTF
        out_path.parent.mkdir(parents=True, exist_ok=True)
        font.save(str(out_path))

        hint_tables = [t.strip() for t in ("fpgm", "prep", "cvt ") if t in font]
        elapsed = time.monotonic() - t0
        return {
            "family": fcfg["family_name"],
            "ps_name": f"{fcfg['ps_prefix']}-{style}",
            "out_path": str(out_path),
            "size_bytes": out_path.stat().st_size,
            "cn_added": cn_added,
            "cn_fallback_added": cn_fallback_added,
            "pua_scaled": pua_stats["scaled_to_single_cell"],
            "box_count": box_count,
            "hint_tables": hint_tables,
            "elapsed": elapsed,
        }
    finally:
        font.close()


def pack_ttc(ttf_paths: list[Path], out_ttc: Path) -> None:
    """Pack multiple static TTFs into a TrueType Collection with table sharing."""
    ttc = TTCollection()
    fonts: list[TTFont] = []
    try:
        for p in ttf_paths:
            f = TTFont(str(p))
            fonts.append(f)
            ttc.fonts.append(f)
        out_ttc.parent.mkdir(parents=True, exist_ok=True)
        ttc.save(str(out_ttc), shareTables=True)
    finally:
        for f in fonts:
            f.close()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_install_txt(group_label: str, fmt_label: str, families: list[str]) -> str:
    fams = "\n".join(f"  - {fam}" for fam in families)
    return (
        f"Luoyu Blend ({group_label} - {fmt_label})\n"
        f"==================================================\n\n"
        f"Included Font Families (6 weights each: Regular, Medium, Italic, Medium Italic, Bold, Bold Italic):\n"
        f"{fams}\n\n"
        f"Installation:\n"
        f"  - Windows: Select the font file(s), right-click -> 'Install' (or 'Install for all users').\n"
        f"             Both Unhinted and Hinted packages use distinct family names and can coexist.\n"
        f"  - macOS:   Double-click the font file(s) -> 'Install Font' in Font Book.\n"
        f"  - Linux:   Copy to ~/.local/share/fonts/ and run `fc-cache -fv`.\n\n"
        f"License:\n"
        f"  SIL Open Font License 1.1 (see OFL.txt included in this archive).\n"
    )


def create_release_packages(
    dist_dir: Path,
    group_ttfs: dict[str, list[tuple[str, Path]]],
    ttc_paths: dict[str, Path],
) -> None:
    """Build the 4 release ZIP archives and SHA256SUMS.txt in dist/release/."""
    release_dir = dist_dir / "release"
    release_dir.mkdir(parents=True, exist_ok=True)
    ofl_path = ROOT_DIR / "OFL.txt"
    if not ofl_path.exists():
        raise FileNotFoundError(f"Missing OFL.txt at {ofl_path}")
    ofl_bytes = ofl_path.read_bytes()

    group_meta = {
        "unhinted": {
            "label": "Unhinted (2K/4K HiDPI)",
            "ttc_zip": "LuoyuBlend-Unhinted-TTC.zip",
            "ttf_zip": "LuoyuBlend-Unhinted-TTF.zip",
            "families": ["Luoyu Blend (0.6:1.2)", "Luoyu Blend Slim (0.5:1.0)"],
        },
        "hinted": {
            "label": "Hinted (1080P Sharp)",
            "ttc_zip": "LuoyuBlend-Hinted-TTC.zip",
            "ttf_zip": "LuoyuBlend-Hinted-TTF.zip",
            "families": ["Luoyu Blend Hinted (0.6:1.2)", "Luoyu Blend Slim Hinted (0.5:1.0)"],
        },
    }

    checksum_targets: list[tuple[str, Path]] = []

    for group in ("unhinted", "hinted"):
        meta = group_meta[group]
        ttc_path = ttc_paths[group]

        # 1. TTC zip
        ttc_zip_path = release_dir / meta["ttc_zip"]
        with zipfile.ZipFile(ttc_zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(ttc_path, arcname=ttc_path.name)
            zf.writestr("OFL.txt", ofl_bytes)
            zf.writestr(
                "INSTALL.txt",
                build_install_txt(meta["label"], "TTC Collection", meta["families"]),
            )
        checksum_targets.append((ttc_zip_path.name, ttc_zip_path))

        # 2. TTF zip (grouped by family folder)
        ttf_zip_path = release_dir / meta["ttf_zip"]
        with zipfile.ZipFile(ttf_zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for folder_name, ttf_path in group_ttfs[group]:
                zf.write(ttf_path, arcname=f"{folder_name}/{ttf_path.name}")
            zf.writestr("OFL.txt", ofl_bytes)
            zf.writestr(
                "INSTALL.txt",
                build_install_txt(meta["label"], "Static TTF", meta["families"]),
            )
        checksum_targets.append((ttf_zip_path.name, ttf_zip_path))

        # Also include standalone TTC checksums
        checksum_targets.append((ttc_path.name, ttc_path))

    # Write SHA256SUMS.txt
    checksum_lines = [
        f"{sha256_file(path)}  {label}"
        for label, path in sorted(checksum_targets, key=lambda x: x[0])
    ]
    sums_path = release_dir / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    print(f"\nWrote checksums: {sums_path.relative_to(ROOT_DIR)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build all Luoyu Blend font families & release packages")
    parser.add_argument("--configs-dir", type=Path, default=DEFAULT_CONFIGS_DIR)
    parser.add_argument("--fonts-dir", type=Path, default=DEFAULT_FONTS_DIR)
    parser.add_argument("--dist-dir", type=Path, default=DEFAULT_DIST_DIR)
    parser.add_argument(
        "--workers",
        type=int,
        default=min(os.cpu_count() or 4, 6),
        help="Parallel worker processes (default: min(cpu_count, 6))",
    )
    args = parser.parse_args()

    t_start = time.monotonic()
    configs: list[dict[str, Any]] = []
    for name in CONFIG_FILES:
        cfg_path = args.configs_dir / name
        if not cfg_path.exists():
            print(f"ERROR: Config not found: {cfg_path}", file=sys.stderr)
            sys.exit(1)
        with open(cfg_path, "r", encoding="utf-8") as f:
            configs.append(yaml.safe_load(f))

    # Prepare 24 build tasks
    tasks: list[dict[str, Any]] = []
    group_ttfs: dict[str, list[tuple[str, Path]]] = {"unhinted": [], "hinted": []}

    for cfg in configs:
        ps_prefix = cfg["font"]["ps_prefix"]
        group = cfg["font"]["group"]
        for style in cfg["styles"]:
            out_path = args.dist_dir / "ttf" / ps_prefix / f"{ps_prefix}-{style}.ttf"
            tasks.append(
                {
                    "config": cfg,
                    "style": style,
                    "fonts_dir": str(args.fonts_dir),
                    "out_path": str(out_path),
                }
            )
            group_ttfs[group].append((ps_prefix, out_path))

    print(f"Building {len(tasks)} static TTF fonts across 4 families (workers={args.workers})...")
    results: list[dict[str, Any]] = []

    if args.workers <= 1:
        for task in tasks:
            res = build_single_ttf(task)
            results.append(res)
            print(
                f"  [OK] {res['ps_name']:<34} | {res['size_bytes']/1024/1024:5.2f} MiB | "
                f"CN+{res['cn_added']} (fb+{res['cn_fallback_added']}) | "
                f"PUA_scaled={res['pua_scaled']} | hint={res['hint_tables']} | {res['elapsed']:.1f}s"
            )
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            future_map = {executor.submit(build_single_ttf, t): t for t in tasks}
            for fut in as_completed(future_map):
                res = fut.result()
                results.append(res)
                print(
                    f"  [OK] {res['ps_name']:<34} | {res['size_bytes']/1024/1024:5.2f} MiB | "
                    f"CN+{res['cn_added']} (fb+{res['cn_fallback_added']}) | "
                    f"PUA_scaled={res['pua_scaled']} | hint={res['hint_tables']} | {res['elapsed']:.1f}s"
                )

    # Pack TTC collections (with shareTables=True)
    print("\nPacking TrueType Collections (.ttc with shareTables=True)...")
    ttc_paths = {
        "unhinted": args.dist_dir / "LuoyuBlend-Unhinted.ttc",
        "hinted": args.dist_dir / "LuoyuBlend-Hinted.ttc",
    }
    for group in ("unhinted", "hinted"):
        t_ttc = time.monotonic()
        paths = [p for _, p in group_ttfs[group]]
        pack_ttc(paths, ttc_paths[group])
        size_mb = ttc_paths[group].stat().st_size / (1024 * 1024)
        print(
            f"  [OK] {ttc_paths[group].name:<30} ({len(paths)} subfonts, "
            f"{size_mb:.2f} MiB, {time.monotonic()-t_ttc:.1f}s)"
        )

    # Create release ZIP packages + SHA256SUMS.txt
    print("\nCreating GitHub Release archives in dist/release/ ...")
    create_release_packages(args.dist_dir, group_ttfs, ttc_paths)

    print("\nRelease artifacts:")
    for item in sorted((args.dist_dir / "release").iterdir()):
        size_mb = item.stat().st_size / (1024 * 1024)
        print(f"  {item.name:<34} {size_mb:7.2f} MiB ({item.stat().st_size:,} bytes)")

    print(f"\nTotal build time: {time.monotonic() - t_start:.1f}s")


if __name__ == "__main__":
    main()
