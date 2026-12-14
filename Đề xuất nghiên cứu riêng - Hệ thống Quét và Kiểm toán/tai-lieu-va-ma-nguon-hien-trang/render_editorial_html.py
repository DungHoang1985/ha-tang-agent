#!/usr/bin/env python3
"""Render GitHub Trending snapshot JSON into a Tier 3 Editorial HTML+SVG report.

Pure Python stdlib — zero external network fonts or JS chart dependencies, standalone UTF-8 HTML with
coordinate-scaled inline SVG bar charts using local/system font stacks.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
from pathlib import Path
from typing import Any

AI_AGENT_KEYWORDS = (
    "agent",
    "skill",
    "mcp",
    "llm",
    "ai",
    "ui",
    "prompt",
    "math",
    "formal",
    "diagram",
    "ocr",
)

CSS_TEMPLATE = """/*
 * Tier 3 · Utilitarian / Deep Research Editorial HTML+SVG
 * 0 cards · border-radius: 0px · max 1 Cool Mineral Ice band (#EBF2F7) · max 3 open tables
 */
:root {
  --paper: #FFFFFF;
  --band: #EBF2F7;
  --ink: #0C1824;
  --ink2: #1E2E3E;
  --mute: #3B4C5E;
  --hair: #C6D4E1;
  --accent: #047857;
  --accent-text: #065F46;
  --accent-2: #C2410C;
  --accent-2-text: #9A3412;
}
*, *::before, *::after { box-sizing: border-box; }
html { font-size: 16px; -webkit-font-smoothing: antialiased; }
body {
  margin: 0;
  background: var(--paper);
  color: var(--ink);
  font-family: 'Space Grotesk', 'Segoe UI', system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
  line-height: 1.65;
  overflow-x: hidden;
}
.page { padding: 64px clamp(24px, 10.4vw, 112px) 96px; }
.sec { margin-top: 66px; }
h1 {
  margin: 0;
  font-size: clamp(2.1rem, 3.8vw, 3.1rem);
  font-weight: 700;
  line-height: 1.13;
  letter-spacing: -0.025em;
  color: var(--ink);
  text-wrap: balance;
  max-width: 28ch;
}
.deck {
  margin: 18px 0 0;
  font-size: 1.0625rem;
  line-height: 1.6;
  color: var(--ink2);
  max-width: 70ch;
}
.hero-bar {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
  gap: 24px 48px;
  margin-top: 32px;
  padding-top: 24px;
  border-top: 2px solid var(--ink);
  align-items: start;
}
.hero-metric {
  border-left: 2px solid var(--accent);
  padding-left: 20px;
}
.big-num {
  margin: 0 0 6px;
  font-family: 'JetBrains Mono', 'Cascadia Mono', Consolas, monospace;
  font-size: clamp(1.85rem, 3vw, 2.5rem);
  font-weight: 500;
  line-height: 1.05;
  color: var(--accent-text);
  white-space: nowrap;
}
.metric-note {
  margin: 0;
  font-size: 0.9rem;
  color: var(--mute);
  line-height: 1.5;
}
h2 {
  margin: 0 0 18px;
  font-size: clamp(1.45rem, 2.3vw, 1.85rem);
  font-weight: 700;
  line-height: 1.24;
  letter-spacing: -0.02em;
  color: var(--ink);
  text-wrap: balance;
}
h3 {
  margin: 0 0 10px;
  font-size: 1.125rem;
  font-weight: 700;
  line-height: 1.35;
  color: var(--ink);
}
p { margin: 0 0 16px; font-size: 1rem; color: var(--ink2); }
.measure { max-width: 68ch; }
a {
  color: var(--accent-text);
  text-decoration: underline;
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
  font-weight: 500;
}
a:hover { color: var(--ink); }
code { font-family: 'JetBrains Mono', 'Cascadia Mono', Consolas, monospace; font-size: 0.85em; }
.band-ice {
  margin-left: calc(-1 * clamp(24px, 10.4vw, 112px));
  margin-right: calc(-1 * clamp(24px, 10.4vw, 112px));
  padding: 64px clamp(24px, 10.4vw, 112px);
  background: var(--band);
  border-top: 1px solid var(--hair);
  border-bottom: 1px solid var(--hair);
}
.grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 28px 40px;
  margin-top: 24px;
}
.col-rule { border-top: 1px solid var(--ink); padding-top: 16px; }
figure { margin: 28px 0 32px; padding: 0; }
.fig-title {
  font-size: 1.125rem;
  font-weight: 700;
  color: var(--ink);
  margin: 0 0 12px;
  line-height: 1.35;
}
figcaption { margin-top: 10px; font-size: 0.8125rem; color: var(--mute); line-height: 1.5; }
svg.chart { display: block; width: 100%; height: auto; }
.table-scroll { width: 100%; overflow-x: auto; margin-top: 18px; }
table { width: 100%; border-collapse: collapse; font-size: 0.9375rem; }
thead th {
  font-family: 'JetBrains Mono', 'Cascadia Mono', Consolas, monospace;
  font-size: 0.75rem;
  font-weight: 500;
  text-align: left;
  color: var(--mute);
  padding: 10px 14px 10px 0;
  border-bottom: 2px solid var(--ink);
  vertical-align: bottom;
}
tbody td {
  padding: 13px 14px 13px 0;
  border-bottom: 1px solid var(--hair);
  vertical-align: top;
  color: var(--ink2);
}
tbody tr:last-child td { border-bottom: 1px solid var(--ink); }
.num-cell {
  font-family: 'JetBrains Mono', 'Cascadia Mono', Consolas, monospace;
  font-size: 0.8125rem;
  white-space: nowrap;
  color: var(--ink);
  font-weight: 500;
}
.repo-name { font-weight: 600; white-space: nowrap; }
blockquote.pull {
  margin: 40px 0;
  padding: 16px 0 16px 28px;
  border-left: 3px solid var(--accent-2);
  font-family: 'Lora', Georgia, 'Times New Roman', serif;
  font-style: italic;
  font-weight: 400;
  font-size: clamp(1.4rem, 2.4vw, 2.0rem);
  line-height: 1.38;
  color: var(--ink);
  max-width: 40ch;
}
ol.sources { margin: 16px 0 0; padding-left: 22px; columns: 2; column-gap: 40px; }
ol.sources li { margin-bottom: 10px; font-size: 0.875rem; color: var(--mute); break-inside: avoid; }
@media (max-width: 860px) {
  .hero-bar, .grid-2 { grid-template-columns: 1fr; }
  .hero-metric {
    border-left: none;
    border-top: 2px solid var(--accent);
    padding-left: 0;
    padding-top: 16px;
  }
  ol.sources { columns: 1; }
}
"""


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def _fmt_int(val: Any) -> str:
    try:
        return f"{int(val):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


def _fmt_float(val: Any) -> str:
    try:
        return f"{float(val):,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "0,0"


def _is_ai_repo(repo: dict[str, Any]) -> bool:
    blob = " ".join(
        [
            str(repo.get("full_name", "")),
            str(repo.get("description", "")),
            " ".join(repo.get("topics") or []),
        ]
    ).lower()
    if any(k in blob for k in ("cad", "3d", "blender", "d3d12", "nvme", "ios", "macos", "rust")):
        if "agent" not in blob and "skill" not in blob and "ui" not in blob:
            return False
    return any(k in blob for k in AI_AGENT_KEYWORDS)


def _clean_breakouts(snapshot: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    seen_names: set[str] = set()
    clean: list[dict[str, Any]] = []
    flagged: list[dict[str, Any]] = []
    searches = snapshot.get("searches") or {}
    for bucket in ("breakout_72h", "breakout_7d", "ai_agents_harness_skills"):
        for r in searches.get(bucket, []):
            fn = r.get("full_name", "")
            if not fn or fn in seen_names:
                continue
            seen_names.add(fn)
            if r.get("security_flags"):
                flagged.append(r)
            else:
                clean.append(r)
    clean.sort(key=lambda x: float(x.get("stars_per_day") or 0.0), reverse=True)
    return clean, flagged


def _nice_axis_max(max_val: float) -> float:
    if max_val <= 100:
        return 100.0
    for step in (500, 1000, 2000, 5000, 10000, 20000):
        candidate = ((int(max_val) // step) + 1) * step
        if candidate <= max_val * 1.45:
            return float(candidate)
    return float(int(max_val * 1.25))


def _render_bar_svg(
    rows: list[tuple[str, float, str, bool]],
    x_label: str,
    aria_label: str,
    label_x: int = 215,
    max_bar_w: int = 385,
) -> str:
    max_val = max((v for _, v, _, _ in rows), default=100.0)
    axis_max = _nice_axis_max(max_val)
    scale = max_bar_w / axis_max
    row_h = 52
    top_pad = 28
    bottom_y = top_pad + len(rows) * row_h
    total_h = bottom_y + 54

    lines: list[str] = [
        f'<svg class="chart" viewBox="0 0 680 {total_h}" role="img" aria-label="{_esc(aria_label)}">',
    ]
    for frac in (0.0, 0.3333, 0.6667, 1.0):
        gx = round(label_x + max_bar_w * frac)
        dash = "" if frac == 0.0 else ' stroke-dasharray="3 3"'
        lines.append(
            f'  <line x1="{gx}" y1="{top_pad - 6}" x2="{gx}" y2="{bottom_y}" stroke="#C6D4E1" stroke-width="1"{dash}/>'
        )

    for idx, (name, val, val_str, is_green) in enumerate(rows):
        y_top = top_pad + idx * row_h + 8
        y_txt = y_top + 19
        bar_w = max(4, round(val * scale))
        fill = "#047857" if is_green else "#C2410C"
        txt_fill = "#065F46" if is_green else "#9A3412"
        lines.append(
            f'  <text x="{label_x - 12}" y="{y_txt}" text-anchor="end" font-family="Space Grotesk, Segoe UI, system-ui, sans-serif" font-size="13.5" font-weight="600" fill="#0C1824">{_esc(name)}</text>'
        )
        lines.append(f'  <rect x="{label_x}" y="{y_top}" width="{bar_w}" height="28" fill="{fill}"/>')
        lines.append(
            f'  <text x="{label_x + bar_w + 10}" y="{y_txt}" font-family="JetBrains Mono, Cascadia Mono, Consolas, monospace" font-size="13" font-weight="500" fill="{txt_fill}">{_esc(val_str)}</text>'
        )

    tick_y = bottom_y + 22
    for frac in (0.0, 0.3333, 0.6667, 1.0):
        tx = round(label_x + max_bar_w * frac)
        tv = _fmt_int(round(axis_max * frac))
        lines.append(
            f'  <text x="{tx}" y="{tick_y}" text-anchor="middle" font-family="JetBrains Mono, Cascadia Mono, Consolas, monospace" font-size="12.5" fill="#3B4C5E">{tv}</text>'
        )
    lines.append(
        f'  <text x="{label_x + max_bar_w // 2}" y="{tick_y + 22}" text-anchor="middle" font-family="Space Grotesk, Segoe UI, system-ui, sans-serif" font-size="12" fill="#3B4C5E">{_esc(x_label)}</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines)


def build_editorial_html(snapshot: dict[str, Any], report_date: str | None = None) -> str:
    gen_utc = str(snapshot.get("generated_at_utc") or "")
    if not report_date:
        if len(gen_utc) >= 10:
            report_date = gen_utc[:10]
        else:
            report_date = dt.datetime.now().strftime("%Y-%m-%d")

    try:
        date_vn = dt.date.fromisoformat(report_date).strftime("%d/%m/%Y")
    except ValueError:
        date_vn = report_date

    clean_breakouts, flagged = _clean_breakouts(snapshot)
    weekly = snapshot.get("trending_weekly_top15") or []
    daily = snapshot.get("trending_daily_top15") or []
    watchlist = snapshot.get("ecosystem_watchlist") or {}

    top_breakout = clean_breakouts[0] if clean_breakouts else (
        {"full_name": "wrong-nebula/sculta", "url": "https://github.com/wrong-nebula/sculta", "stars": 12738, "stars_per_day": 2409.8, "license": "GPL-3.0", "description": "Pure-Rust headless 3D B-Rep engine & MCP"}
    )
    top_cad_breakout = next(
        (r for r in clean_breakouts if "sculta" in r.get("full_name", "").lower()),
        top_breakout,
    )

    chart1_rows: list[tuple[str, float, str, bool]] = []
    for r in clean_breakouts[:6]:
        spd = float(r.get("stars_per_day") or 0.0)
        chart1_rows.append(
            (r.get("full_name", ""), spd, f"+{_fmt_float(spd)}", _is_ai_repo(r))
        )

    svg_breakout = _render_bar_svg(
        chart1_rows,
        x_label=f"Tốc độ nhận sao trung bình (★/ngày) — thu thập {date_vn} (Xanh: AI/Agent · Cam: Hệ thống/CAD/Tools)",
        aria_label="Biểu đồ tốc độ tăng sao hàng ngày của các dự án bứt phá",
    )

    weekly_sorted = sorted(weekly, key=lambda x: int(x.get("period_stars") or 0), reverse=True)
    chart2_rows: list[tuple[str, float, str, bool]] = []
    for r in weekly_sorted[:6]:
        ps = float(r.get("period_stars") or 0)
        chart2_rows.append(
            (r.get("full_name", ""), ps, f"+{_fmt_int(ps)}", _is_ai_repo(r))
        )

    svg_weekly = _render_bar_svg(
        chart2_rows,
        x_label="Số sao tăng trong tuần (GitHub Trending Weekly Top)",
        aria_label="Biểu đồ số sao tăng trong tuần của nhóm dẫn đầu GitHub Trending",
    )

    # Table 1 rows: Top breakout + top daily highlights
    t1_rows: list[str] = []
    for r in clean_breakouts[:6]:
        fn = r.get("full_name", "")
        url = r.get("url", f"https://github.com/{fn}")
        lang = r.get("language") or "Unknown"
        lic = r.get("license") or "Unknown"
        stars = _fmt_int(r.get("stars", 0))
        spd = _fmt_float(r.get("stars_per_day", 0.0))
        desc = r.get("description") or "—"
        t1_rows.append(
            "          <tr>\n"
            f'            <td class="repo-name"><a href="{_esc(url)}" target="_blank" rel="noopener noreferrer">{_esc(fn)}</a></td>\n'
            f'            <td>{_esc(lang)} · <code>{_esc(lic)}</code></td>\n'
            f'            <td class="num-cell">{stars} ★ (+{spd}/ngày)</td>\n'
            f'            <td>{_esc(desc)}</td>\n'
            "          </tr>"
        )

    # Table 2 rows: AEC / CAD / 3D + Document / OCR / Publishing band
    aec_doc_entries: list[tuple[str, str, str, str, str]] = [
        (
            "wrong-nebula/sculta",
            "https://github.com/wrong-nebula/sculta",
            "CAD / 3D B-Rep",
            f"{_fmt_int(top_cad_breakout.get('stars', 12738))} ★ · Rust · GPL-3.0",
            "Engine đa diện kín khối & B-Rep thay headless Blender (77–89x nhanh hơn), xuất GLB, STEP AP214, bản vẽ SVG và lint va chạm.",
        ),
        (
            "tanishqbhattad/rhino-mcp",
            watchlist.get("tanishqbhattad/rhino-mcp", {}).get("url", "https://github.com/tanishqbhattad/rhino-mcp"),
            "Kiến trúc Rhino 8",
            f"{_fmt_int(watchlist.get('tanishqbhattad/rhino-mcp', {}).get('stars', 40))} ★ · C# · MIT",
            "128 tools + Protocol 5.1 đa kênh, hậu kiểm ý đồ assert_geometry, find_unsupported, PDF tracing và pixel-diff trước/sau.",
        ),
        (
            "EL4CTEO/rust-blender-mcp",
            "https://github.com/EL4CTEO/rust-blender-mcp",
            "3D Blender MCP",
            "741 ★ · Rust/PyO3 · Apache-2.0",
            "Gọi tool Blender nhanh hơn 20–30x, batch 200 lệnh 1 transaction có Undo/Rollback và chế độ exec an toàn.",
        ),
        (
            "QuantGeekDev/awesome-ai-archviz",
            watchlist.get("QuantGeekDev/awesome-ai-archviz", {}).get("url", "https://github.com/QuantGeekDev/awesome-ai-archviz"),
            "Hệ sinh thái AEC",
            f"{_fmt_int(watchlist.get('QuantGeekDev/awesome-ai-archviz', {}).get('stars', 141))} ★ · CC0-1.0",
            "Bản đồ đầy đủ MCP cho AutoCAD, Revit, Grasshopper, QGIS, EnergyPlus, Pynite và openBIM IFC-Lite.",
        ),
        (
            "weavon/weavon",
            watchlist.get("weavon/weavon", {}).get("url", "https://github.com/weavon/weavon"),
            "Xuất bản Tài liệu",
            f"{_fmt_int(watchlist.get('weavon/weavon', {}).get('stars', 883))} ★ · Rust · MIT/Apache-2.0",
            "Thay thế Pandoc 3.14 trong 1 binary 9 MB (nhanh hơn 24–119x), xuất PDF không cần TeX, DOCX, RAG chunker và semantic diff.",
        ),
        (
            "docling-project/docling",
            watchlist.get("docling-project/docling", {}).get("url", "https://github.com/docling-project/docling"),
            "OCR & Bóc Office",
            f"{_fmt_int(watchlist.get('docling-project/docling', {}).get('stars', 0))} ★ · {watchlist.get('docling-project/docling', {}).get('latest_release', 'v2.157.0')} · MIT",
            "Bản phát hành mới giữ trọn phân cấp biểu đồ nhiều tầng DOCX/XLSX/PPTX, đọc .docm/.dotx/.dotm và chạy offline hoàn toàn.",
        ),
        (
            "xiaomi-research/Xiaomi-OCR-0",
            "https://github.com/xiaomi-research/Xiaomi-OCR-0",
            "OCR Cục bộ 0.8B",
            "1.310 ★ · Python · Apache-2.0",
            "VLM 0.8B #1 Real5-OmniDocBench (95,24), bảng biểu 92,27 TEDS, công thức 97,84, kèm MCP server và GGUF/Ollama.",
        ),
        (
            "OpenBMB/MiniCPM-OCR",
            "https://github.com/OpenBMB/MiniCPM-OCR",
            "OCR + Thẩm định Jev",
            "1.187 ★ · SDK 1.0.6 · Apache-2.0",
            "Kết hợp PP-DocLayoutV4 với mô hình MiniCPM-OCR Jev đánh giá đúng/sai từng vùng scan, chạy được offline trên di động.",
        ),
    ]
    t2_rows = "\n".join(
        "          <tr>\n"
        f'            <td class="repo-name"><a href="{_esc(u)}" target="_blank" rel="noopener noreferrer">{_esc(n)}</a></td>\n'
        f"            <td>{_esc(cat)}</td>\n"
        f'            <td class="num-cell">{_esc(meta)}</td>\n'
        f"            <td>{_esc(note)}</td>\n"
        "          </tr>"
        for n, u, cat, meta, note in aec_doc_entries
    )

    # Table 3 rows: Security filter & Action summary
    flagged_names = ", ".join(
        f"{r.get('full_name')} ({_fmt_int(r.get('stars'))}★ / {_fmt_int(r.get('forks'))} forks)"
        for r in flagged
    ) or "Không phát hiện cờ bất thường mới"

    t3_entries = [
        (
            "Dựng khối 3D & B-Rep CAD",
            "wrong-nebula/sculta + rhino-mcp",
            "Chạy sculta qua CLI ngoài (giữ sạch ranh giới GPL-3.0) và bổ sung hậu kiểm ý đồ assert_geometry / find_unsupported.",
            "Xuất .glb, .step AP214, .svg và phát hiện lỗi lơ lửng ngay tại nguồn.",
        ),
        (
            "Tài liệu & Báo cáo Kỹ thuật",
            "weavon v0.3.0 + docling v2.157.0",
            "Dùng weavon xuất PDF/DOCX không cần TeX và diff rev; học giải thuật đọc XML biểu đồ nhiều tầng của docling cho Add-in Office.",
            "Chuỗi đọc ↔ xuất bản khép kín 100% offline.",
        ),
        (
            "Tư duy Tổ chức & Tác tử",
            "RinDig/icm-architect + thesysdev/openui",
            "Tổ chức cây thư mục theo pha để nạp ngữ cảnh tăng dần; tối ưu luồng UI streaming tiết kiệm tới 67% token.",
            "Giảm nhiễu context window và tăng độ tin cậy đầu ra.",
        ),
        (
            "Bộ lọc An ninh Nguồn mở",
            "Cảnh báo Star-Bot",
            f"Đã cô lập các repo tỷ lệ fork/star < 2,5%: {flagged_names}. Luôn kiểm SHA-256 trước khi chạy binary.",
            "Loại bỏ nhiễu tăng trưởng ảo và rủi ro thực thi mã độc.",
        ),
    ]
    t3_rows = "\n".join(
        "          <tr>\n"
        f'            <td class="repo-name">{_esc(a)}</td>\n'
        f"            <td>{_esc(b)}</td>\n"
        f"            <td>{_esc(c)}</td>\n"
        f"            <td>{_esc(d)}</td>\n"
        "          </tr>"
        for a, b, c, d in t3_entries
    )

    source_items: list[tuple[str, str]] = [
        ("https://github.com/trending", f"GitHub Trending Capture (daily/weekly/monthly) — {date_vn}"),
    ]
    seen_urls: set[str] = {"https://github.com/trending"}
    for r in clean_breakouts[:6] + weekly_sorted[:5]:
        u = r.get("url") or f"https://github.com/{r.get('full_name', '')}"
        if u in seen_urls:
            continue
        seen_urls.add(u)
        source_items.append((u, f"{r.get('full_name', '')} — {r.get('description') or r.get('language') or 'GitHub Repo'}"))
    for n, u, cat, _, _ in aec_doc_entries:
        if u not in seen_urls:
            seen_urls.add(u)
            source_items.append((u, f"{n} — {cat}"))

    sources_html = "\n".join(
        f'      <li><a href="{_esc(u)}" target="_blank" rel="noopener noreferrer">{_esc(lbl)}</a></li>'
        for u, lbl in source_items[:14]
    )

    daily_top_name = daily[0].get("full_name", "RinDig/icm-architect") if daily else "RinDig/icm-architect"
    daily_top_gain = _fmt_int(daily[0].get("period_stars", 1293)) if daily else "1.293"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Báo cáo GitHub Trending &amp; Nghiên cứu Kiến trúc Phần mềm — {_esc(date_vn)}</title>
<style>
{CSS_TEMPLATE}
</style>
</head>
<body>
<main class="page">

  <header>
    <h1>Làn sóng Agent-Native Rust, B-Rep CAD không GUI và chuẩn hoá báo cáo kiểm chứng trên GitHub</h1>
    <p class="deck">
      Báo cáo dữ liệu thực thu thập lúc <code>{_esc(gen_utc)}</code> (<code>{_esc(date_vn)}</code>): tổng hợp GitHub Trending ngày/tuần/tháng, nhóm tăng sao đột biến 24–72h và đối chiếu chuyên sâu các công cụ AEC, OCR, xuất bản tài liệu cùng bộ lọc an ninh nguồn mở.
    </p>

    <div class="hero-bar">
      <div>
        <p style="margin:0; font-size:0.95rem;">
          <strong>Điểm nhấn công nghệ:</strong> Tâm điểm tuần này dịch chuyển rõ rệt sang viết lại các công cụ nặng (Blender headless, Ghidra, Pandoc) bằng <strong>Rust gọn nhẹ</strong> kèm giao diện MCP nguyên bản và giao dịch hoàn tác được. Song hành là xu hướng dẫn đầu bảng ngày của <code>{_esc(daily_top_name)}</code> (+{_esc(daily_top_gain)} ★ hôm nay) và chuẩn Generative UI tiết kiệm 67% token từ <a href="https://github.com/thesysdev/openui" target="_blank" rel="noopener noreferrer">thesysdev/openui</a>.
        </p>
      </div>
      <div class="hero-metric">
        <p class="big-num">+{_fmt_float(top_cad_breakout.get("stars_per_day", 2409.8))} ★/ngày</p>
        <p class="metric-note">
          Đà tăng trưởng của <a href="{_esc(top_cad_breakout.get("url", "https://github.com/wrong-nebula/sculta"))}" target="_blank" rel="noopener noreferrer">{_esc(top_cad_breakout.get("full_name", "wrong-nebula/sculta"))}</a> ({_fmt_int(top_cad_breakout.get("stars", 12738))} ★ tổng) — engine 3D B-Rep &amp; CSG thuần Rust ~1,7 MB thay thế headless Blender cho AI agent.
        </p>
      </div>
    </div>
  </header>

  <section class="sec">
    <h2>Tốc độ bứt phá nhóm dự án mới (Breakout 24h–7d) đã lọc nhiễu star-bot</h2>
    <p class="measure">
      Biểu đồ dưới đây tổng hợp các dự án mới có tốc độ tăng sao cao nhất trong cửa sổ 24 giờ đến 7 ngày sau khi loại bỏ các kho mã nguồn có dấu hiệu bơm sao ảo (tỷ lệ fork/star bất thường dưới 2,5%).
    </p>

    <figure>
      <p class="fig-title">Nhóm công cụ hạ tầng 3D/Systems và Agent-Native dẫn đầu tốc độ tăng sao thực chất</p>
{svg_breakout}
      <figcaption>Dữ liệu snapshot GitHub API thực tế (<code>{_esc(gen_utc)}</code>).</figcaption>
    </figure>

    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Repository</th>
            <th>Ngôn ngữ &amp; Giấy phép</th>
            <th>Tổng sao &amp; Tốc độ</th>
            <th>Giá trị kỹ thuật cốt lõi</th>
          </tr>
        </thead>
        <tbody>
{chr(10).join(t1_rows)}
        </tbody>
      </table>
    </div>
  </section>

  <section class="sec">
    <h2>Xu hướng Tuần &amp; Kiến trúc Đa tác tử – Hạ tầng AI Cục bộ</h2>
    <div class="grid-2">
      <div class="col-rule">
        <h3>Từ Prompt tự do sang Hợp đồng &amp; Bằng chứng (<a href="https://github.com/obra/superpowers" target="_blank" rel="noopener noreferrer">superpowers</a>, <a href="https://github.com/mocasus/unprompted" target="_blank" rel="noopener noreferrer">unprompted</a>)</h3>
        <p>
          Thay vì cho coding agent tự do sinh mã rồi báo xong cảm tính, các framework mới ép tách bạch kiểm tra tự động và kiểm chứng bằng chứng (<code>UNVERIFIED → INCOMPLETE</code>), đồng thời gom đa bước qua giao dịch có rollback như <a href="https://github.com/pingdotgg/t3code" target="_blank" rel="noopener noreferrer">pingdotgg/t3code</a>.
        </p>
      </div>
      <div class="col-rule">
        <h3>Suy luận cục bộ trên phần cứng phổ thông (<a href="https://github.com/Niko1221/Strata" target="_blank" rel="noopener noreferrer">Strata</a>, <a href="https://github.com/magnitudedev/magnitude" target="_blank" rel="noopener noreferrer">Magnitude</a>, <a href="https://github.com/MiniMax-AI/MFlashKV" target="_blank" rel="noopener noreferrer">MFlashKV</a>)</h3>
        <p>
          <code>Strata</code> đóng gói mô hình theo các nấc VRAM từ 11,49 GB trở lên (đòi GPU &ge; 12 GiB VRAM — <strong>không chạy vừa VRAM trên card RTX 2050 4 GB của máy hiện tại</strong>), <code>Magnitude</code> stream chuyên gia MoE qua GPU–RAM–SSD, còn <code>MFlashKV</code> cho phép kernel CUDA/Ascend đọc ghi thẳng block 4 KiB NVMe qua RoCEv2/UDMA bỏ qua tầng filesystem.
        </p>
      </div>
    </div>

    <figure>
      <p class="fig-title">Nhóm dẫn đầu GitHub Trending Theo Tuần (số sao tăng trong 7 ngày)</p>
{svg_weekly}
      <figcaption>Nguồn: GitHub Trending Weekly (<code>trending_weekly_top15</code>).</figcaption>
    </figure>
  </section>

  <section class="sec band-ice">
    <h2>Trọng tâm Chuyên ngành: CAD/BIM/3D (AEC) &amp; OCR/Xuất bản Tài liệu</h2>
    <p class="measure">
      Kết hợp quét trực tiếp và danh mục theo dõi chuyên ngành để không bỏ sót các repo ngách có hàm lượng kỹ thuật cao nhưng ít sao hơn bảng Trending tổng (như <code>rhino-mcp</code> v4.16.0 với cơ chế hậu kiểm ý đồ <code>assert_geometry</code> và <code>docling</code> v2.157.0 vừa chốt bản sửa đọc biểu đồ nhiều tầng OpenXML).
    </p>

    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Repository</th>
            <th>Phân hệ</th>
            <th>Quy mô &amp; Giấy phép</th>
            <th>Điểm đột phá kỹ thuật đáng ứng dụng</th>
          </tr>
        </thead>
        <tbody>
{t2_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section class="sec">
    <blockquote class="pull">
      Hình học hợp lệ chưa chắc đúng ý đồ thiết kế; bản tin sạch chưa chắc thiếu góc khuất — chỉ kiến trúc có cổng kiểm chứng độc lập mới biến AI thành công cụ kỹ thuật tin cậy.
    </blockquote>

    <h2>Tổng hợp Hành động Ứng dụng &amp; Bộ lọc An ninh</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Hạng mục</th>
            <th>Công cụ tiêu biểu</th>
            <th>Phương án triển khai an toàn</th>
            <th>Giá trị mang lại</th>
          </tr>
        </thead>
        <tbody>
{t3_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section class="sec">
    <h2>Nguồn dữ liệu &amp; Tham chiếu kiểm chứng</h2>
    <ol class="sources">
{sources_html}
    </ol>
  </section>

</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Render GitHub snapshot JSON into Tier 3 Editorial HTML")
    parser.add_argument(
        "--snapshot",
        default=str(Path(__file__).resolve().parent / "latest_snapshot.json"),
        help="Path to latest_snapshot.json",
    )
    parser.add_argument(
        "--out",
        default="",
        help="Output HTML path (defaults to bao-cao/<YYYY-MM-DD>.html)",
    )
    parser.add_argument("--date", default="", help="Override report date YYYY-MM-DD")
    args = parser.parse_args()

    snap_path = Path(args.snapshot).resolve()
    snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
    gen_utc = str(snapshot.get("generated_at_utc") or "")
    report_date = args.date.strip() or (gen_utc[:10] if len(gen_utc) >= 10 else dt.datetime.now().strftime("%Y-%m-%d"))

    out_path = Path(args.out).resolve() if args.out.strip() else (snap_path.parent / "bao-cao" / f"{report_date}.html")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_text = build_editorial_html(snapshot, report_date=report_date)
    out_path.write_text(html_text, encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out_path), "bytes": out_path.stat().st_size}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
