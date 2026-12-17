# Third-Party Notices & Attributions

**Luoyu Blend** (`Luoyu-Blend-Mono`) is a derivative monospace font family built by merging open-source upstream fonts and icons. All compiled font binaries (`.ttf` / `.ttc`) are distributed under the **SIL Open Font License, Version 1.1** (see [OFL.txt](OFL.txt)), while the original build scripts, configurations, and preview tooling in this repository are licensed under the **MIT License** (see [LICENSE](LICENSE)).

---

## 1. Upstream Font Sources

### Maple Mono
- **Author / Copyright**: Copyright (c) 2021-2026 subframe7536
- **Repository**: <https://github.com/subframe7536/maple-font>
- **License**: SIL Open Font License, Version 1.1 (fonts); MIT License (build scripts)
- **Usage in Luoyu Blend**: Provides all Latin/ASCII glyphs, programming ligatures (`GSUB`/`calt`), cursive italics, Unicode Box Drawing characters (`U+2500–U+257F`), TrueType Hinting tables (`fpgm`/`prep`/`cvt ` for Hinted variants), and embedded Nerd Fonts glyphs (standard 600-width and v8 Slim `SL` 500-width static TTF builds).

### LXGW WenKai Screen (霞鹜文楷屏幕阅读版)
- **Author / Copyright**: Copyright (c) 2021-2026 LXGW (落霞孤鹜); derived from Klee One, Copyright (c) 2020 Fontworks Inc.
- **Repository**: <https://github.com/lxgw/LxgwWenKai-Screen> (upstream: <https://github.com/lxgw/LxgwWenKai>)
- **License**: SIL Open Font License, Version 1.1
- **Usage in Luoyu Blend**: Provides CJK Ideographs, CJK punctuation, and Kana (`LXGWWenKaiMonoGBScreen.ttf`, single screen-optimized thickened weight) for `Regular`, `Italic`, `Medium`, and `MediumItalic` weights, as well as rare-CJK fallback coverage for `Bold` / `BoldItalic`.

### LXGW ZhenKai (霞鹜臻楷)
- **Author / Copyright**: Copyright (c) 2021-2026 LXGW (落霞孤鹜); derived from LXGW WenKai / Klee One, Copyright (c) 2020 Fontworks Inc.
- **Repository**: <https://github.com/lxgw/LxgwZhenKai>
- **License**: SIL Open Font License, Version 1.1
- **Usage in Luoyu Blend**: Provides bolder CJK strokes (`LXGWZhenKaiSlabGB-Regular.ttf`; only CJK glyphs are imported, Latin Slab glyphs are excluded) for `Bold` and `BoldItalic` weights so bold Chinese text remains crisp without synthetic emboldening.

### Nerd Fonts
- **Author / Copyright**: Copyright (c) 2014-2026 Ryan L McIntyre and Nerd Fonts contributors
- **Repository**: <https://github.com/ryanoasis/nerd-fonts>
- **License**: MIT License (individual icon sets retain their respective open-source licenses as documented in the Nerd Fonts repository)
- **Usage in Luoyu Blend**: Private Use Area developer & Powerline icons bundled via Maple Mono NF/NFMono, strictly normalized to single-cell monospace width (`1 × en_width`) with zero cell overflow.

---

## 2. Reference Projects & Build Tooling

### JetBrainsLxgwNerdMono (Reference Inspiration)
- **Author**: lvbibir
- **Repository**: <https://github.com/lvbibir/JetBrainsLxgwNerdMono>
- **Relationship**: Architectural inspiration for combining a Latin/NerdFont monospace base with LXGW WenKai Screen + LXGW ZhenKai at a strict 2:1 CJK ratio via `fontTools`. All scripts in `Luoyu-Blend-Mono` were authored cleanly from scratch with independent implementations for composite glyph decomposition, single-cell `NFMono` bounding-box normalization, native TrueType Hinting preservation, Windows GDI 4-weight naming compliance, and dual-family `.ttc` packaging.

### fontTools
- **Repository**: <https://github.com/fonttools/fonttools>
- **License**: MIT License
- **Usage**: OpenType/TrueType binary table manipulation, glyph decomposition/scaling, and `TTCollection` (`shareTables=True`) packaging.
