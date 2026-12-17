#!/usr/bin/env python3
"""Fetch and inspect upstream source fonts for Luoyu Blend.

Downloads:
- Maple Mono static TTFs (4 variants: standard/slim x hinted/unhinted, no CN, no VF)
  from subframe7536/maple-font GitHub Releases (including prereleases for v8 SL).
- LXGW WenKai Mono GB Screen from lxgw/LxgwWenKai-Screen.
- LXGW ZhenKai GB (Slab) from lxgw/LxgwZhenKai.

Normalizes extracted files into fonts/ and prints a full metrics & hinting audit.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import requests
from fontTools.ttLib import TTFont

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_FONTS_DIR = ROOT_DIR / "fonts"

REQUIRED_STYLES = [
    "Regular",
    "Medium",
    "Italic",
    "MediumItalic",
    "Bold",
    "BoldItalic",
]

# Slot -> ordered list of preferred asset names (NFMono preferred, NF fallback)
MAPLE_SLOTS: dict[str, list[str]] = {
    "standard_unhinted": [
        "MapleMono-NFMono-unhinted.zip",
        "MapleMono-NF-unhinted.zip",
    ],
    "standard_hinted": [
        "MapleMono-NFMono.zip",
        "MapleMono-NF.zip",
    ],
    "slim_unhinted": [
        "MapleMonoSL-NFMono-unhinted.zip",
        "MapleMonoSL-NF-unhinted.zip",
    ],
    "slim_hinted": [
        "MapleMonoSL-NFMono.zip",
        "MapleMonoSL-NF.zip",
    ],
}

PUA_SAMPLE_CODEPOINTS = [0xE0B0, 0xE0A0, 0xF015, 0xE73C, 0xF120]
PUA_RANGES = [(0xE000, 0xF8FF), (0xF0000, 0xFFFFD)]


def github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Luoyu-Blend-Mono-Fetcher/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_releases(repo: str, per_page: int = 10) -> list[dict[str, Any]]:
    url = f"https://api.github.com/repos/{repo}/releases"
    resp = requests.get(
        url,
        headers=github_headers(),
        params={"per_page": per_page},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def select_maple_release(releases: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Pick the newest release (including prereleases) that provides all 4 Maple Mono slots."""
    for rel in releases:
        if rel.get("draft"):
            continue
        assets_by_name = {a["name"]: a for a in rel.get("assets", [])}
        resolved: dict[str, dict[str, Any]] = {}
        ok = True
        for slot, candidates in MAPLE_SLOTS.items():
            matched = None
            for cand in candidates:
                if cand in assets_by_name:
                    matched = assets_by_name[cand]
                    break
            if matched is None:
                ok = False
                break
            resolved[slot] = matched
        if ok:
            return rel, resolved
    raise RuntimeError(
        "Could not find a subframe7536/maple-font release containing all 4 required "
        "standard/slim hinted/unhinted NF static TTF archives."
    )


def select_single_asset_release(
    releases: list[dict[str, Any]],
    asset_candidates: list[str],
    allow_prerelease: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    for rel in releases:
        if rel.get("draft"):
            continue
        if rel.get("prerelease") and not allow_prerelease:
            continue
        assets_by_name = {a["name"]: a for a in rel.get("assets", [])}
        for cand in asset_candidates:
            if cand in assets_by_name:
                return rel, assets_by_name[cand]
    raise RuntimeError(f"Could not find any of {asset_candidates} in releases.")


def download_bytes(url: str, label: str) -> bytes:
    print(f"  Downloading {label} ...")
    resp = requests.get(url, headers=github_headers(), stream=True, timeout=120)
    resp.raise_for_status()
    buf = io.BytesIO()
    total = int(resp.headers.get("Content-Length", "0") or "0")
    downloaded = 0
    for chunk in resp.iter_content(chunk_size=1024 * 256):
        if chunk:
            buf.write(chunk)
            downloaded += len(chunk)
    size_mb = downloaded / (1024 * 1024)
    if total:
        print(f"    Downloaded {size_mb:.2f} MiB ({downloaded} bytes)")
    else:
        print(f"    Downloaded {size_mb:.2f} MiB")
    return buf.getvalue()


def download_to_file(url: str, dest: Path, label: str, force: bool = False) -> None:
    if dest.exists() and not force:
        print(f"  [cached] {dest.relative_to(ROOT_DIR)}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = download_bytes(url, label)
    dest.write_bytes(data)


def extract_maple_styles(zip_bytes: bytes, dest_dir: Path, slot_name: str) -> dict[str, str]:
    """Extract the 6 static TTF styles from a Maple Mono release archive."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted_origins: dict[str, str] = {}

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        ttf_members = [
            name
            for name in zf.namelist()
            if name.lower().endswith(".ttf")
            and not Path(name).name.startswith(".")
            and "__MACOSX" not in name
        ]

        for style in REQUIRED_STYLES:
            pattern = re.compile(rf"-{style}\.ttf$", re.IGNORECASE)
            matches = [m for m in ttf_members if pattern.search(Path(m).name)]
            # Exclude variable fonts if somehow present
            matches = [m for m in matches if "[" not in m and "VF" not in Path(m).name]
            if not matches:
                raise RuntimeError(
                    f"Style '{style}' not found in {slot_name} archive. "
                    f"Available TTFs: {[Path(m).name for m in ttf_members]}"
                )
            if len(matches) > 1:
                # Prefer shortest filename (e.g. non-CN / non-extra suffix)
                matches.sort(key=lambda m: len(Path(m).name))
            member = matches[0]
            out_path = dest_dir / f"{style}.ttf"
            out_path.write_bytes(zf.read(member))
            extracted_origins[style] = Path(member).name

    return extracted_origins


def inspect_font(path: Path) -> dict[str, Any]:
    font = TTFont(str(path), lazy=True)
    try:
        upm = font["head"].unitsPerEm
        is_vf = "fvar" in font
        cmap = font["cmap"].getBestCmap() or {}
        hmtx = font["hmtx"]

        a_gn = cmap.get(ord("A"))
        a_width = hmtx[a_gn][0] if a_gn else None

        zh_gn = cmap.get(0x4E2D)  # '中'
        zh_width = hmtx[zh_gn][0] if zh_gn else None

        pua_samples: dict[str, int | None] = {}
        for cp in PUA_SAMPLE_CODEPOINTS:
            gn = cmap.get(cp)
            pua_samples[f"U+{cp:04X}"] = hmtx[gn][0] if gn else None

        pua_widths: dict[int, int] = {}
        for cp, gn in cmap.items():
            if any(start <= cp <= end for start, end in PUA_RANGES):
                w = hmtx[gn][0]
                pua_widths[w] = pua_widths.get(w, 0) + 1

        hint_tables = [t for t in ("fpgm", "prep", "cvt ") if t in font]

        hinted_glyphs = 0
        if "glyf" in font:
            glyf = font["glyf"]
            for gn in font.getGlyphOrder():
                g = glyf[gn]
                if hasattr(g, "program") and g.program and len(g.program.getBytecode()) > 0:
                    hinted_glyphs += 1

        has_calt = False
        if "GSUB" in font and font["GSUB"].table.FeatureList:
            has_calt = any(
                f.FeatureTag == "calt"
                for f in font["GSUB"].table.FeatureList.FeatureRecord
            )

        return {
            "path": str(path.relative_to(ROOT_DIR)),
            "upm": upm,
            "is_vf": is_vf,
            "a_width": a_width,
            "zh_width": zh_width,
            "pua_samples": pua_samples,
            "pua_width_histogram": pua_widths,
            "hint_tables": hint_tables,
            "hinted_glyphs": hinted_glyphs,
            "has_calt": has_calt,
            "num_glyphs": len(font.getGlyphOrder()),
        }
    finally:
        font.close()


def print_audit(fonts_dir: Path) -> None:
    print("\n" + "=" * 88)
    print("SOURCE FONT METRICS & HINTING AUDIT")
    print("=" * 88)

    # Audit Maple Mono slots (check all 6 styles for VF/UPM/A-width, print Regular + summary)
    for slot in MAPLE_SLOTS:
        slot_dir = fonts_dir / "maple" / slot
        print(f"\n[Maple Mono: {slot}]")
        for style in REQUIRED_STYLES:
            fp = slot_dir / f"{style}.ttf"
            if not fp.exists():
                print(f"  MISSING: {fp}")
                continue
            info = inspect_font(fp)
            if info["is_vf"]:
                raise RuntimeError(f"Variable font detected (forbidden): {fp}")
            pua_str = ", ".join(
                f"{k}={v}" for k, v in info["pua_samples"].items()
            )
            hist_str = ", ".join(
                f"{w}({cnt})" for w, cnt in sorted(info["pua_width_histogram"].items())
            )
            hint_str = ",".join(t.strip() for t in info["hint_tables"]) or "none"
            print(
                f"  {style:<12} | UPM={info['upm']:<4} | 'A'={str(info['a_width']):<4} | "
                f"hint=[{hint_str:<13}] ({info['hinted_glyphs']:>4} gl) | "
                f"calt={str(info['has_calt']):<5} | PUA hist: {hist_str}"
            )
            if style == "Regular":
                print(f"               | PUA samples: {pua_str}")

    # Audit LXGW CJK fonts
    print("\n[LXGW CJK Sources]")
    for rel_path in [
        Path("lxgw/LXGWWenKaiMonoGBScreen.ttf"),
        Path("lxgw/LXGWZhenKaiSlabGB-Regular.ttf"),
    ]:
        fp = fonts_dir / rel_path
        if not fp.exists():
            print(f"  MISSING: {fp}")
            continue
        info = inspect_font(fp)
        hint_str = ",".join(t.strip() for t in info["hint_tables"]) or "none"
        print(
            f"  {rel_path.name:<32} | UPM={info['upm']:<4} | 'A'={str(info['a_width']):<4} | "
            f"'中'={str(info['zh_width']):<4} | glyphs={info['num_glyphs']:<5} | "
            f"hint=[{hint_str}] ({info['hinted_glyphs']} gl)"
        )
    print("=" * 88)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch upstream source fonts for Luoyu Blend")
    parser.add_argument(
        "--fonts-dir",
        type=Path,
        default=DEFAULT_FONTS_DIR,
        help="Target directory for downloaded source fonts (default: fonts/)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download all files even if already cached locally",
    )
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="Skip downloading and only audit existing files in fonts/",
    )
    args = parser.parse_args()
    fonts_dir: Path = args.fonts_dir

    if args.audit_only:
        print_audit(fonts_dir)
        return

    manifest: dict[str, Any] = {"maple": {}, "lxgw": {}}

    try:
        print("[1/3] Querying subframe7536/maple-font releases (including prereleases)...")
        maple_releases = fetch_releases("subframe7536/maple-font", per_page=10)
        maple_rel, maple_assets = select_maple_release(maple_releases)
        maple_tag = maple_rel["tag_name"]
        print(f"  Selected Maple Mono release: {maple_tag} (prerelease={maple_rel['prerelease']})")
        manifest["maple"]["tag"] = maple_tag
        manifest["maple"]["prerelease"] = maple_rel["prerelease"]
        manifest["maple"]["slots"] = {}

        for slot, asset in maple_assets.items():
            slot_dir = fonts_dir / "maple" / slot
            expected_files = [slot_dir / f"{s}.ttf" for s in REQUIRED_STYLES]
            is_nfmono = "NFMono" in asset["name"]
            print(
                f"  Slot '{slot}' -> {asset['name']} "
                f"({'native NFMono' if is_nfmono else 'NF (will enforce 1x NFMono in build)'})"
            )
            if all(p.exists() for p in expected_files) and not args.force:
                print(f"    [cached] {slot_dir.relative_to(ROOT_DIR)} (6 static TTFs)")
                extracted = {s: f"{s}.ttf" for s in REQUIRED_STYLES}
            else:
                zip_bytes = download_bytes(asset["browser_download_url"], asset["name"])
                extracted = extract_maple_styles(zip_bytes, slot_dir, slot)

            manifest["maple"]["slots"][slot] = {
                "asset_name": asset["name"],
                "download_url": asset["browser_download_url"],
                "native_nfmono": is_nfmono,
                "styles": {
                    style: {
                        "original_name": extracted[style],
                        "sha256": sha256_file(slot_dir / f"{style}.ttf"),
                    }
                    for style in REQUIRED_STYLES
                },
            }

        print("\n[2/3] Querying lxgw/LxgwWenKai-Screen releases...")
        wk_releases = fetch_releases("lxgw/LxgwWenKai-Screen", per_page=5)
        wk_rel, wk_asset = select_single_asset_release(
            wk_releases, ["LXGWWenKaiMonoGBScreen.ttf"]
        )
        print(f"  Selected LXGW WenKai Screen release: {wk_rel['tag_name']} -> {wk_asset['name']}")
        wk_dest = fonts_dir / "lxgw" / "LXGWWenKaiMonoGBScreen.ttf"
        download_to_file(
            wk_asset["browser_download_url"], wk_dest, wk_asset["name"], force=args.force
        )
        manifest["lxgw"]["wenkai_screen"] = {
            "tag": wk_rel["tag_name"],
            "asset_name": wk_asset["name"],
            "download_url": wk_asset["browser_download_url"],
            "sha256": sha256_file(wk_dest),
        }

        print("\n[3/3] Querying lxgw/LxgwZhenKai releases...")
        zk_releases = fetch_releases("lxgw/LxgwZhenKai", per_page=5)
        zk_rel, zk_asset = select_single_asset_release(
            zk_releases,
            ["LXGWZhenKaiGB-Regular.ttf", "LXGWZhenKaiSlabGB-Regular.ttf"],
        )
        print(f"  Selected LXGW ZhenKai release: {zk_rel['tag_name']} -> {zk_asset['name']}")
        zk_dest = fonts_dir / "lxgw" / "LXGWZhenKaiSlabGB-Regular.ttf"
        download_to_file(
            zk_asset["browser_download_url"], zk_dest, zk_asset["name"], force=args.force
        )
        manifest["lxgw"]["zhenkai"] = {
            "tag": zk_rel["tag_name"],
            "asset_name": zk_asset["name"],
            "download_url": zk_asset["browser_download_url"],
            "sha256": sha256_file(zk_dest),
        }

        manifest_path = fonts_dir / "sources_manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"\nSaved source manifest: {manifest_path.relative_to(ROOT_DIR)}")

    except Exception as exc:
        print(f"\nERROR: Failed to fetch upstream fonts: {exc}", file=sys.stderr)
        print(
            "\nIf network access is blocked, please manually download and place files under fonts/:\n"
            "  1. https://github.com/subframe7536/maple-font/releases (v8.x prerelease)\n"
            "     - MapleMono-NFMono-unhinted.zip (or MapleMono-NF-unhinted.zip) -> fonts/maple/standard_unhinted/{Style}.ttf\n"
            "     - MapleMono-NF.zip -> fonts/maple/standard_hinted/{Style}.ttf\n"
            "     - MapleMonoSL-NF-unhinted.zip -> fonts/maple/slim_unhinted/{Style}.ttf\n"
            "     - MapleMonoSL-NF.zip -> fonts/maple/slim_hinted/{Style}.ttf\n"
            "  2. https://github.com/lxgw/LxgwWenKai-Screen/releases/latest\n"
            "     - LXGWWenKaiMonoGBScreen.ttf -> fonts/lxgw/LXGWWenKaiMonoGBScreen.ttf\n"
            "  3. https://github.com/lxgw/LxgwZhenKai/releases/latest\n"
            "     - LXGWZhenKaiSlabGB-Regular.ttf -> fonts/lxgw/LXGWZhenKaiSlabGB-Regular.ttf\n",
            file=sys.stderr,
        )
        sys.exit(1)

    print_audit(fonts_dir)


if __name__ == "__main__":
    main()
