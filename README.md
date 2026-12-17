# Luoyu Blend (`Luoyu-Blend-Mono`)

[![Font License: SIL OFL 1.1](https://img.shields.io/badge/Font_License-SIL_OFL_1.1-blue.svg)](OFL.txt)
[![Code License: MIT](https://img.shields.io/badge/Code_License-MIT-green.svg)](LICENSE)
[![CJK Ratio: 2:1](https://img.shields.io/badge/CJK_Ratio-Strict_2%3A1-orange.svg)](#核心特性)
[![Icons: NFMono 1x](https://img.shields.io/badge/Nerd_Font-NFMono_1x-purple.svg)](#核心特性)

> **Maple Mono 英文（含连字、手写斜体与严格单格 `NFMono` 图标）× 霞鹜文楷 / 霞鹜臻楷中文** — 面向现代代码编辑器与终端的 **严格 2:1 等宽、双宽度流派 × 双分辨率渲染** 开源融合字体族。

---

## 核心特性

- **严格 2:1 中英文等宽**：中文宽度严格锁定为英文的 2 倍（`600:1200` 或 `500:1000`），Markdown 表格、注释对齐、Unicode 制表符（`U+2500–U+257F`）零偏移。
- **严格单格 `NFMono` 图标**：所有 Nerd Font 私有区图标强制单格等宽（`1 × en_width`）且非 Powerline 图标轮廓严格收敛在单格边界内，Windows Terminal / tmux / Starship 零裁切、零错位。
- **真·Hinted 与 Unhinted 双分辨率**：Hinted 版完整保留 Maple Mono 原生 TrueType Hinting（`fpgm` / `prep` / `cvt ` 及 1800+ 字形指令），适配 1080P 低分屏锐利显示；Unhinted 版零残留指令，适配 2K / 4K / Retina 高分屏平滑渲染。
- **双宽度流派 + 六字重覆盖**：同时提供 `0.6:1.2` 舒展版与 `0.5:1.0` 紧凑版（基于 Maple Mono v8 `SL`），完整覆盖 `Regular / Medium / Bold` 与手写风格 `Italic / MediumItalic / BoldItalic`。
- **真·粗体中文不发虚**：常规与中等字重采用 **霞鹜文楷屏幕阅读版**（`LXGWWenKaiMonoGBScreen`），粗体字重采用 **霞鹜臻楷**（`LXGWZhenKai`），彻底告别系统伪粗体发糊发虚。
- **Windows 完美共存**：4 套字体族全英文纯 ASCII 命名完全隔离，严格遵循 Windows GDI 4 字重兼容规范，可同时安装 Unhinted 与 Hinted 两份 `.ttc` 互不冲突。

---

## 选型对照表

不知道选哪套？看你的 **屏幕分辨率** 和 **代码密度偏好** 即可：

| 字体族名 (`font-family`) | 渲染版本 | 比例流派 (`UPM=1000`) | 中文视觉缩放 | 推荐屏幕 | 推荐场景 |
| --- | --- | --- | --- | --- | --- |
| **`Luoyu Blend`** | Unhinted | `0.6 : 1.2` (`600 / 1200`) | `1.08×` | 2K / 4K / macOS Retina | 日常开发、追求圆润舒展呼吸感 |
| **`Luoyu Blend Slim`** | Unhinted | `0.5 : 1.0` (`500 / 1000`) | `1.00×` | 2K / 4K / macOS Retina | 左右分屏、日志排查、偏爱高信息密度 |
| **`Luoyu Blend Hinted`** | Hinted | `0.6 : 1.2` (`600 / 1200`) | `1.08×` | 1080P / Windows 非 HiDPI | 1080P 显示器追求字形锐利清晰 |
| **`Luoyu Blend Slim Hinted`** | Hinted | `0.5 : 1.0` (`500 / 1000`) | `1.00×` | 1080P / Windows 非 HiDPI | 1080P 笔记本小屏 + 高密度终端 |

> **下载建议**：
> - **首选 `.ttc` 合集包**（体积更小、一键安装同分辨率下的舒展 + 紧凑共 12 个字重）：
>   - 2K / 4K 用户下载 `LuoyuBlend-Unhinted-TTC.zip`
>   - 1080P 用户下载 `LuoyuBlend-Hinted-TTC.zip`
> - **按需安装单族 / Linux 或特定软件**：下载 `LuoyuBlend-Unhinted-TTF.zip` 或 `LuoyuBlend-Hinted-TTF.zip`。

---

## 效果预览

> **截图占位区（供维护者补充）**：请启动本地预览页 `preview/index.html` 截取对比图，保存至仓库 `assets/` 目录后即可自动展示：
> - `assets/preview-comparison.png`：建议尺寸 **`1600 × 900` px**（100% 缩放，展示 4 族同屏 2:1 标尺、框线表、连字与手写斜体）
> - `assets/preview-hinted-vs-unhinted.png`：建议尺寸 **`1400 × 700` px**（1080P 屏幕 `12px / 13px` 下 Hinted vs Unhinted 细节局部放大对比）

<!-- 放入截图后取消下方注释即可生效：
![Luoyu Blend 4-Family Comparison](assets/preview-comparison.png)
![Hinted vs Unhinted Sharpness Comparison](assets/preview-hinted-vs-unhinted.png)
-->

---

## 快速配置（复制即用）

### Windows 安装

1. 从 [GitHub Releases](../../releases) 下载对应的 `-TTC.zip` 压缩包并解压。
2. 右键 `.ttc` 文件 → **为所有用户安装**（或直接双击安装）。
3. 可同时安装 `LuoyuBlend-Unhinted.ttc` 与 `LuoyuBlend-Hinted.ttc`，4 个字体族名完全独立，互不覆盖。

### VS Code (`settings.json`)

```jsonc
{
  // 2K/4K 舒展版: "Luoyu Blend" | 2K/4K 紧凑版: "Luoyu Blend Slim"
  // 1080P 舒展版: "Luoyu Blend Hinted" | 1080P 紧凑版: "Luoyu Blend Slim Hinted"
  "editor.fontFamily": "'Luoyu Blend', monospace",
  "editor.fontSize": 14,
  "editor.lineHeight": 1.6,
  "editor.fontLigatures": true,
  "terminal.integrated.fontFamily": "'Luoyu Blend Slim', monospace",
  "terminal.integrated.fontSize": 13
}
```

### Windows Terminal (`settings.json`)

```jsonc
{
  "profiles": {
    "defaults": {
      "font": {
        // 1080P 推荐 "Luoyu Blend Slim Hinted"，2K/4K 推荐 "Luoyu Blend Slim"
        "face": "Luoyu Blend Slim Hinted",
        "size": 11,
        "weight": "normal"
      }
    }
  }
}
```

### Web / CSS

```css
@font-face {
  font-family: "Luoyu Blend";
  src: url("/fonts/LuoyuBlend/LuoyuBlend-Regular.ttf") format("truetype");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

pre, code {
  font-family: "Luoyu Blend", monospace;
  font-variant-ligatures: contextual;
  font-feature-settings: "calt" 1;
}
```

---

## 本地一键复现构建

环境要求：Python `>= 3.11` 与 [`uv`](https://docs.astral.sh/uv/)（支持 WSL / Linux / macOS / Windows PowerShell）。

```bash
# 1. 安装依赖 (fontTools, PyYAML, requests)
uv sync

# 2. 自动从 GitHub Releases 拉取并核验上游源字体（含 Maple Mono v8 prerelease）
uv run python scripts/fetch_sources.py

# 3. 构建全部 4 套字体族（24 个静态 TTF + 2 个共享表 TTC + 4 个 Release ZIP + SHA256SUMS.txt）
uv run python scripts/build_all.py

# 4. 运行自动化验收门禁（校验 24 个子字体的 2:1、NFMono、连字、Hinting、GDI 命名与 OFL 元数据）
uv run python scripts/verify.py
```

### 启动本地可视化对比页

```bash
uv run python -m http.server 8000
# 浏览器打开 http://localhost:8000/preview/index.html
```

---

## 仓库结构

```text
Luoyu-Blend-Mono/
├── .github/workflows/build-release.yml   # GitHub Actions 自动构建、门禁校验与 Release 发布
├── configs/                              # 4 份 YAML 构建配置（双分辨率 × 双宽度流派）
├── scripts/
│   ├── fetch_sources.py                  # 拉取上游静态 TTF 并打印度量 / Hinting 审计表
│   ├── build_all.py                      # 核心合并、NFMono 归一化、Hinting 保留与 TTC/ZIP 打包
│   └── verify.py                         # 24 子字体全量合规断言门禁
├── preview/index.html                    # 本地 4 族对比验收页
├── OFL.txt                               # SIL Open Font License 1.1 全文（字体产物协议）
├── LICENSE                               # MIT License（脚本与配置协议）
├── THIRD_PARTY_NOTICES.md                # 上游字体、图标与参考项目完整致谢
└── pyproject.toml                        # uv / Python 依赖配置
```

---

## 致谢与版权声明

本项目由以下优秀开源项目融合构建，完整版权与许可细则请参阅 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)：

- **[Maple Mono](https://github.com/subframe7536/maple-font)**（subframe7536，SIL OFL 1.1）：英文字符、编程连字、手写斜体、TrueType Hinting 与 Nerd Font 基础字形
- **[霞鹜文楷屏幕阅读版](https://github.com/lxgw/LxgwWenKai-Screen)**（LXGW / Klee One by Fontworks Inc.，SIL OFL 1.1）：常规 / 中等字重中文（注：上游屏幕阅读版仅发布单字重加粗版 `LXGWWenKaiMonoGBScreen.ttf`，故 Regular 与 Medium 共享该字重以保证屏幕清晰度）
- **[霞鹜臻楷](https://github.com/lxgw/LxgwZhenKai)**（LXGW，SIL OFL 1.1）：粗体字重中文（仅提取 CJK 字形）
- **[Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)**（Ryan L McIntyre，MIT）：终端与开发图标集
- **[JetBrainsLxgwNerdMono](https://github.com/lvbibir/JetBrainsLxgwNerdMono)**（lvbibir）：2:1 中英文混排构建思路参考

## 许可证

- **字体产物（`.ttf` / `.ttc`）**：遵循 **SIL Open Font License 1.1**，详见 [OFL.txt](OFL.txt)。
- **构建脚本、配置文件与预览页面**：遵循 **MIT License**，详见 [LICENSE](LICENSE)。
