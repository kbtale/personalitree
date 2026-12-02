"""
Zero-CDN, self-contained HTML and print-to-PDF report renderer for PersonaliTree.
"""

from html import escape
import math
from typing import Any

RADAR_MIN_TRAITS = 3
RADAR_SIZE = 280
RADAR_CENTER = 140
RADAR_RADIUS = 92
RADAR_LABEL_MAX = 18
SCALE_MAX = 5.0


def _radar_svg(traits: dict[str, dict[str, Any]]) -> str:
    """Render an inline SVG radar chart for instruments with 3+ scored traits."""
    entries = [
        (data["name"], float(data["average"]))
        for data in traits.values()
        if isinstance(data.get("average"), int | float)
    ]
    if len(entries) < RADAR_MIN_TRAITS:
        return ""

    count = len(entries)
    rings = []
    for level in range(1, 6):
        radius = RADAR_RADIUS * (level / SCALE_MAX)
        pts = []
        for idx in range(count):
            angle = -math.pi / 2 + (2 * math.pi * idx / count)
            x = RADAR_CENTER + radius * math.cos(angle)
            y = RADAR_CENTER + radius * math.sin(angle)
            pts.append(f"{x:.1f},{y:.1f}")
        rings.append(
            f'<polygon points="{" ".join(pts)}" fill="none" '
            f'stroke="#d6cfc2" stroke-width="1" />'
        )

    axes = []
    labels = []
    data_pts = []
    for idx, (name, value) in enumerate(entries):
        angle = -math.pi / 2 + (2 * math.pi * idx / count)
        ax = RADAR_CENTER + RADAR_RADIUS * math.cos(angle)
        ay = RADAR_CENTER + RADAR_RADIUS * math.sin(angle)
        axes.append(
            f'<line x1="{RADAR_CENTER}" y1="{RADAR_CENTER}" '
            f'x2="{ax:.1f}" y2="{ay:.1f}" stroke="#d6cfc2" stroke-width="1" />'
        )

        clamped = max(0.0, min(SCALE_MAX, value))
        dx = RADAR_CENTER + RADAR_RADIUS * (clamped / SCALE_MAX) * math.cos(angle)
        dy = RADAR_CENTER + RADAR_RADIUS * (clamped / SCALE_MAX) * math.sin(angle)
        data_pts.append(f"{dx:.1f},{dy:.1f}")

        lx = RADAR_CENTER + (RADAR_RADIUS + 26) * math.cos(angle)
        ly = RADAR_CENTER + (RADAR_RADIUS + 26) * math.sin(angle)
        short = name if len(name) <= RADAR_LABEL_MAX else f"{name[:16]}."
        labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" '
            f'dominant-baseline="middle" font-size="10" fill="#1c1b18">'
            f"{escape(short)}</text>"
        )

    polygon = (
        f'<polygon points="{" ".join(data_pts)}" '
        'fill="rgba(45, 90, 67, 0.22)" stroke="#2d5a43" stroke-width="2" />'
    )
    return (
        f'<svg viewBox="0 0 {RADAR_SIZE} {RADAR_SIZE}" width="260" height="260" '
        'role="img" aria-label="Trait radar chart">'
        + "".join(rings)
        + "".join(axes)
        + polygon
        + "".join(labels)
        + "</svg>"
    )


def _render_trait_rows(traits: dict[str, dict[str, Any]]) -> str:
    rows: list[str] = []
    for data in traits.values():
        name = escape(str(data.get("name", "")))
        avg = data.get("average")
        avg_text = "No evidence" if avg is None else f"{float(avg):.2f} / 5.00"
        pct = (
            0 if avg is None else round(max(0.0, min(SCALE_MAX, float(avg))) / 5 * 100)
        )
        label = data.get("label")
        badge = f'<span class="pill">{escape(str(label))}</span>' if label else ""
        coverage = data.get("coverage")
        cov_html = (
            f'<span class="meta">{round(float(coverage) * 100)}% coverage</span>'
            if isinstance(coverage, int | float) and data.get("total_items")
            else ""
        )

        quotes_html = ""
        evidence = data.get("evidence") or []
        if evidence:
            cards = []
            for item in evidence:
                quote = escape(str(item.get("quote", "")))
                platform = escape(str(item.get("platform", "")))
                verified = "Verified quote" if item.get("verified") else "Unverified"
                cards.append(
                    f'<blockquote class="quote">"{quote}"'
                    f"<cite>{platform} ({verified})</cite></blockquote>"
                )
            quotes_html = "".join(cards)

        rows.append(
            f'<div class="trait-row">'
            f'<div class="trait-head"><strong>{name}</strong> {badge} '
            f'<span class="score">{avg_text}</span> {cov_html}</div>'
            f'<div class="bar"><div class="bar-fill" style="width:{pct}%"></div></div>'
            f"{quotes_html}</div>"
        )
    return "".join(rows)


def _render_tree_nodes(nodes: list[dict[str, Any]]) -> str:
    if not nodes:
        return ""
    items: list[str] = []
    for node in nodes:
        platform = escape(str(node.get("platform", "")))
        username = escape(str(node.get("username", "")))
        url = escape(str(node.get("url", "")))
        via = escape(str(node.get("discovered_via", "seed")))
        conf = float(node.get("confidence", 0.0))
        children = _render_tree_nodes(node.get("children") or [])
        items.append(
            f'<li><div class="node"><strong>{platform}/{username}</strong> '
            f'<span class="pill">{via}</span> '
            f'<span class="meta">confidence {conf:.2f}</span>'
            f'<div class="url">{url}</div></div>{children}</li>'
        )
    return f'<ul class="tree">{"".join(items)}</ul>'


def render_html_report(payload: dict[str, Any]) -> str:
    """Render a standalone, print-friendly HTML report with embedded SVG charts."""
    target = payload.get("target") or {}
    username = escape(str(target.get("username", "Profile")))
    status = escape(str(target.get("status", "completed")))
    created = escape(str(target.get("created_at", "")))
    disclaimer = escape(
        str(
            payload.get("disclaimer")
            or (
                "Psychometric estimates are for exploration and research, "
                "not clinical diagnosis."
            )
        )
    )

    sections: list[str] = []
    for instrument in payload.get("instruments") or []:
        if not instrument.get("evaluated"):
            continue
        title = escape(str(instrument.get("name", instrument.get("slug", ""))))
        citation = escape(str(instrument.get("citation", "")))
        summary = instrument.get("summary_code") or instrument.get("type")
        badge = (
            f'<span class="summary-badge">{escape(str(summary))}</span>'
            if summary
            else ""
        )
        traits = instrument.get("traits") or {}
        radar = _radar_svg(traits)
        rows = _render_trait_rows(traits)
        sections.append(
            f'<section class="card">'
            f'<div class="card-head"><div><h2>{title}</h2>'
            f'<p class="citation">{citation}</p></div>{badge}</div>'
            f'<div class="card-grid"><div class="chart">{radar}</div>'
            f'<div class="traits">{rows}</div></div></section>'
        )

    tree_nodes = payload.get("account_tree") or []
    tree_section = ""
    if tree_nodes:
        tree_section = (
            '<section class="card"><h2>Identity Discovery Tree</h2>'
            f"{_render_tree_nodes(tree_nodes)}</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>PersonaliTree Report - {username}</title>
<style>
  :root {{
    --paper: #f8f5ee;
    --surface: #ffffff;
    --ink: #1c1b18;
    --muted: #5c574d;
    --accent: #2d5a43;
    --accent-soft: #e6efe9;
    --ochre: #b07d3b;
    --border: #ddd5c7;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 32px 20px;
    background: var(--paper);
    color: var(--ink);
    font-family: Georgia, "Times New Roman", serif;
    line-height: 1.55;
  }}
  main {{ max-width: 960px; margin: 0 auto; }}
  header {{
    border-bottom: 2px solid var(--ink);
    padding-bottom: 16px;
    margin-bottom: 24px;
  }}
  h1 {{ margin: 0 0 6px 0; font-size: 2rem; font-weight: 600; }}
  h2 {{ margin: 0 0 4px 0; font-size: 1.25rem; }}
  .meta, .citation {{
    color: var(--muted);
    font-family: system-ui, sans-serif;
    font-size: 0.85rem;
    margin: 0;
  }}
  .notice {{
    background: var(--accent-soft);
    border-left: 4px solid var(--accent);
    padding: 12px 16px;
    margin-bottom: 24px;
    font-family: system-ui, sans-serif;
    font-size: 0.9rem;
  }}
  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 20px;
    margin-bottom: 20px;
    break-inside: avoid;
  }}
  .card-head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    margin-bottom: 16px;
  }}
  .summary-badge {{
    background: var(--accent);
    color: #fff;
    padding: 6px 14px;
    border-radius: 999px;
    font-family: system-ui, sans-serif;
    font-weight: 700;
    letter-spacing: 0.04em;
  }}
  .card-grid {{
    display: grid;
    grid-template-columns: 270px 1fr;
    gap: 20px;
    align-items: start;
  }}
  .trait-row {{ margin-bottom: 12px; }}
  .trait-head {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: baseline;
    font-family: system-ui, sans-serif;
    font-size: 0.9rem;
  }}
  .score {{ margin-left: auto; font-weight: 600; }}
  .bar {{
    height: 8px;
    background: #ece6da;
    border-radius: 999px;
    overflow: hidden;
    margin-top: 4px;
  }}
  .bar-fill {{ height: 100%; background: var(--accent); }}
  .pill {{
    background: #efe6d5;
    color: var(--ink);
    padding: 1px 8px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-family: system-ui, sans-serif;
  }}
  .quote {{
    margin: 6px 0 0 0;
    padding: 6px 10px;
    border-left: 3px solid var(--ochre);
    background: #fbf8f1;
    font-size: 0.88rem;
  }}
  .quote cite {{
    display: block;
    color: var(--muted);
    font-style: normal;
    font-size: 0.78rem;
    font-family: system-ui, sans-serif;
  }}
  ul.tree {{
    list-style: none;
    padding-left: 20px;
    border-left: 1px solid var(--border);
  }}
  .node {{
    padding: 8px 12px;
    margin: 6px 0;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: #fdfbf7;
  }}
  .url {{
    font-family: ui-monospace, monospace;
    font-size: 0.8rem;
    color: var(--muted);
    word-break: break-all;
  }}
  @media (max-width: 720px) {{
    .card-grid {{ grid-template-columns: 1fr; }}
  }}
  @media print {{
    body {{ background: #fff; padding: 0; }}
    .card {{ box-shadow: none; }}
  }}
</style>
</head>
<body>
<main>
  <header>
    <h1>PersonaliTree Report: {username}</h1>
    <p class="meta">Status: {status} | Recorded: {created}</p>
  </header>
  <div class="notice">{disclaimer}</div>
  {"".join(sections)}
  {tree_section}
</main>
</body>
</html>"""
