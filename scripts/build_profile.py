#!/usr/bin/env python3
"""Builds the GitHub profile README and its artwork.

Sources of truth (nothing here is maintained by hand except profile.json):
  - Toolbox and Projects: the portfolio site's code (TomerChermesh/portfolio)
  - Claude Skills:        the marketplace catalog (TomerChermesh/claude-skills)

Usage: python3 scripts/build_profile.py --portfolio PATH --skills PATH
The README keeps any text outside the <!-- X:START --> / <!-- X:END --> markers.
"""
import argparse
import base64
import html
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / 'assets'
FONT = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SKILLS_RAW = 'https://raw.githubusercontent.com/TomerChermesh/claude-skills/main'
SKILLS_REPO = 'https://github.com/TomerChermesh/claude-skills'

BG_DEFS = '''<radialGradient id="bg" cx="50%" cy="0%" r="110%">
    <stop offset="0" stop-color="#1f2933"/><stop offset="0.55" stop-color="#05070b"/><stop offset="1" stop-color="#020308"/>
  </radialGradient>
  <radialGradient id="glow" cx="50%" cy="50%" r="50%">
    <stop offset="0.55" stop-color="#3b82f6" stop-opacity="0.55"/><stop offset="1" stop-color="#3b82f6" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="ring" cx="50%" cy="0%" r="100%">
    <stop offset="0" stop-color="#2563eb" stop-opacity="0.9"/><stop offset="1" stop-color="#2563eb" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="core" cx="50%" cy="0%" r="100%">
    <stop offset="0" stop-color="#111827"/><stop offset="1" stop-color="#020617"/>
  </radialGradient>'''

# Material icons (Apache-2.0), 24x24 viewBox; the same set the site uses for its home bubbles
ICONS = {
    'person': 'M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 4c1.93 0 3.5 1.57 3.5 3.5S13.93 13 12 13s-3.5-1.57-3.5-3.5S10.07 6 12 6zm0 14c-2.03 0-4.43-.82-6.14-2.88C7.55 15.8 9.68 15 12 15s4.45.8 6.14 2.12C16.43 19.18 14.03 20 12 20z',
    'puzzle': 'M20.5 11H19V7c0-1.1-.9-2-2-2h-4V3.5C13 2.12 11.88 1 10.5 1S8 2.12 8 3.5V5H4c-1.1 0-1.99.9-1.99 2v3.8H3.5c1.49 0 2.7 1.21 2.7 2.7s-1.21 2.7-2.7 2.7H2V20c0 1.1.9 2 2 2h3.8v-1.5c0-1.49 1.21-2.7 2.7-2.7 1.49 0 2.7 1.21 2.7 2.7V22H17c1.1 0 2-.9 2-2v-4h1.5c1.38 0 2.5-1.12 2.5-2.5S21.88 11 20.5 11z',
    'folder': 'M20 6h-8l-2-2H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2zm-2.06 11L15 15.28 12.06 17l.78-3.33-2.59-2.24 3.41-.29L15 8l1.34 3.14 3.41.29-2.59 2.24.78 3.33z',
    'tools': 'M22.7 19l-9.1-9.1c.9-2.3.4-5-1.5-6.9-2-2-5-2.4-7.4-1.3L9 6 6 9 1.6 4.7C.4 7.1.9 10.1 2.9 12.1c1.9 1.9 4.6 2.4 6.9 1.5l9.1 9.1c.4.4 1 .4 1.4 0l2.3-2.3c.5-.4.5-1.1.1-1.4z',
    'school': 'M5 13.18v4L12 21l7-3.82v-4L12 17l-7-3.82zM12 3 1 9l11 6 9-4.91V17h2V9L12 3z',
    'work': 'M20 6h-4V4c0-1.11-.89-2-2-2h-4c-1.11 0-2 .89-2 2v2H4c-1.11 0-1.99.89-1.99 2L2 19c0 1.11.89 2 2 2h16c1.11 0 2-.89 2-2V8c0-1.11-.89-2-2-2zm-6 0h-4V4h4v2z',
    'spark': 'm19 9 1.25-2.75L23 5l-2.75-1.25L19 1l-1.25 2.75L15 5l2.75 1.25L19 9zm-7.5.5L9 4 6.5 9.5 1 12l5.5 2.5L9 20l2.5-5.5L17 12l-5.5-2.5zM19 15l-1.25 2.75L15 19l2.75 1.25L19 23l1.25-2.75L23 19l-2.75-1.25L19 15z',
    'code': 'M9.4 16.6 4.8 12l4.6-4.6L8 6l-6 6 6 6 1.4-1.4zm5.2 0 4.6-4.6-4.6-4.6L16 6l6 6-6 6-1.4-1.4z',
    'link': 'M3.9 12c0-1.71 1.39-3.1 3.1-3.1h4V7H7c-2.76 0-5 2.24-5 5s2.24 5 5 5h4v-1.9H7c-1.71 0-3.1-1.39-3.1-3.1zM8 13h8v-2H8v2zm9-6h-4v1.9h4c1.71 0 3.1 1.39 3.1 3.1s-1.39 3.1-3.1 3.1h-4V17h4c2.76 0 5-2.24 5-5s-2.24-5-5-5z',
}


def die(msg: str) -> None:
    print(f'✗ {msg}', file=sys.stderr)
    sys.exit(1)


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def icon(name: str, cx: float, cy: float, size: float, fill: str = '#cbd5e1') -> str:
    s = size / 24
    return f'<path d="{ICONS[name]}" fill="{fill}" transform="translate({cx - size / 2:.1f} {cy - size / 2:.1f}) scale({s:.4f})"/>'


def embed(svg_path: Path, x: float, y: float, size: float) -> str:
    """Inline a logo SVG as a data URI, so it renders inside an <img> on GitHub."""
    data = base64.b64encode(svg_path.read_bytes()).decode()
    return f'<image x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" href="data:image/svg+xml;base64,{data}" preserveAspectRatio="xMidYMid meet"/>'


def text_width(text: str, size: float) -> float:
    return len(text) * size * 0.56


def wrap(text: str, size: float, width: float) -> list[str]:
    lines, line = [], ''
    for word in text.split():
        candidate = f'{line} {word}'.strip()
        if text_width(candidate, size) > width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    return lines + ([line] if line else [])


# ---------------------------------------------------------------- sources

def import_map(source: str, base: Path) -> dict[str, Path]:
    """`import X from '../assets/a.svg'` -> {X: path}"""
    return {m[0]: (base / m[1]).resolve() for m in re.findall(r"import\s+(\w+)\s+from\s+'([^']+\.svg)'", source)}


def read_toolbox(portfolio: Path) -> list[dict]:
    view = (portfolio / 'src/views/SkillsView.tsx').read_text()
    logos_src = (portfolio / 'src/constants/skillsLogos.ts').read_text()
    logo_files = import_map(logos_src, portfolio / 'src/constants')
    body = view[view.index('const skills'):view.index('export const SkillsView')]
    categories = []
    for chunk in re.split(r"\n\s*\{\s*\n\s*title:", body)[1:]:
        title = re.match(r"\s*'([^']+)'", chunk)
        logos = re.findall(r"\{\s*id:\s*'([^']+)',\s*icon:\s*(\w+),\s*label:\s*'([^']+)'\s*\}", chunk)
        if not title or not logos:
            die('Could not read a Toolbox category from SkillsView.tsx — did its format change?')
        items = []
        for _id, var, label in logos:
            if var not in logo_files or not logo_files[var].is_file():
                die(f'Toolbox logo {var} ({label}) not found')
            items.append({'label': label, 'logo': logo_files[var]})
        categories.append({'title': title.group(1), 'items': items})
    if not categories:
        die('No Toolbox categories found in SkillsView.tsx')
    return categories


def read_projects(portfolio: Path, descriptions: dict[str, str]) -> list[dict]:
    graph = (portfolio / 'src/components/ProjectsBubbleGraph.tsx').read_text()
    links = dict(re.findall(r"export const (\w+): string = '([^']+)'", (portfolio / 'src/constants/links.ts').read_text()))
    logo_files = import_map(graph, portfolio / 'src/components')
    projects = []
    for block in re.findall(r"\{\s*id:\s*'[^']+',.*?openExternal\(\w+\).*?\}", graph, re.S):
        pid = re.search(r"id:\s*'([^']+)'", block).group(1)
        var = re.search(r"src=\{(\w+)\}", block)
        label = re.search(r"label:\s*'([^']+)'", block)
        link = re.search(r"openExternal\((\w+)\)", block)
        if not (var and label and link) or link.group(1) not in links:
            die(f'Could not read project {pid!r} from ProjectsBubbleGraph.tsx')
        projects.append({
            'id': pid,
            'label': label.group(1),
            'url': links[link.group(1)],
            'logo': logo_files[var.group(1)],
            'description': descriptions.get(pid, ''),
        })
    if not projects:
        die('No projects found in ProjectsBubbleGraph.tsx')
    return projects


def read_claude_skills(skills_repo: Path) -> list[dict]:
    market = json.loads((skills_repo / '.claude-plugin/marketplace.json').read_text())
    out = []
    for p in market['plugins']:
        manifest = json.loads((skills_repo / p['source'] / '.claude-plugin/plugin.json').read_text())
        out.append({
            'name': p['name'],
            'description': p.get('description', ''),
            'version': manifest.get('version', ''),
            'has_card': (skills_repo / 'assets' / f"{p['name']}-card.svg").is_file(),
            'marketplace': market['name'],
        })
    return out


# ---------------------------------------------------------------- artwork

def svg_open(w: int, h: int, label: str) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">',
            f'<defs>{BG_DEFS}</defs>',
            f'<rect width="{w}" height="{h}" rx="22" fill="url(#bg)"/>',
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="22" fill="none" stroke="rgba(148,163,184,0.25)"/>']


def render_header(cfg: dict) -> None:
    W, H = 1280, 360
    cx, cy, R = 1010, 180, 120
    out = svg_open(W, H, f"{cfg['name']}, {cfg['headline'].title()}")
    out += [f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="rgba(37,99,235,0.18)" stroke-dasharray="3 7"/>',
            f'<circle cx="{cx}" cy="{cy}" r="100" fill="url(#glow)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="64" fill="#020617" stroke="rgba(96,165,250,0.9)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="48" fill="url(#ring)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="43" fill="url(#core)"/>',
            icon('person', cx, cy, 52, '#e5e7eb')]
    ring = ['puzzle', 'code', 'folder', 'tools', 'school', 'work', 'spark', 'link']
    for i, name in enumerate(ring):
        a = 2 * math.pi * i / len(ring) - math.pi / 2
        x, y = cx + R * math.cos(a), cy + R * math.sin(a)
        out += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="27" fill="#020617" stroke="rgba(37,99,235,0.7)"/>', icon(name, x, y, 22)]
    out += [f'<text x="80" y="120" font-family="{FONT}" font-size="18" fill="#60a5fa" letter-spacing="3" font-weight="600">{esc(cfg["headline"])}</text>',
            f'<text x="78" y="190" font-family="{FONT}" font-size="66" font-weight="700" fill="#f1f5f9">{esc(cfg["name"])}</text>',
            f'<text x="80" y="236" font-family="{FONT}" font-size="22" fill="#9ca3af">{esc(cfg["tagline"])}</text>',
            '</svg>']
    (ASSETS / 'header.svg').write_text('\n'.join(out))


def render_link_pill(index: int, label: str, primary: bool) -> str:
    h = 40
    w = int(text_width(label, 15) + 40)
    fill = '#2563eb' if primary else '#020617'
    stroke = '#2563eb' if primary else 'rgba(148,163,184,0.55)'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">'
           f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="20" fill="{fill}" stroke="{stroke}"/>'
           f'<text x="{w / 2}" y="{h / 2 + 5}" text-anchor="middle" font-family="{FONT}" font-size="15" font-weight="600" fill="#ffffff">{esc(label)}</text></svg>')
    name = f'link-{index}.svg'
    (ASSETS / name).write_text(svg)
    return name


def render_toolbox(categories: list[dict]) -> None:
    W, PAD, GAP, COLS = 1000, 24, 18, 3
    card_w = (W - 2 * PAD - (COLS - 1) * GAP) / COLS
    tile, tile_gap, label_h = 58, 14, 30
    per_row = 3
    def card_h(cat: dict) -> float:
        rows = math.ceil(len(cat['items']) / per_row)
        return 52 + rows * (tile + label_h) + (rows - 1) * tile_gap + 18
    rows = [categories[i:i + COLS] for i in range(0, len(categories), COLS)]
    row_heights = [max(card_h(c) for c in row) for row in rows]
    H = int(PAD * 2 + sum(row_heights) + GAP * (len(rows) - 1))
    alt = 'Toolbox: ' + '; '.join(f"{c['title']}: {', '.join(i['label'] for i in c['items'])}" for c in categories)
    out = svg_open(W, H, alt)
    y = PAD
    for row, rh in zip(rows, row_heights):
        for col, cat in enumerate(row):
            x = PAD + col * (card_w + GAP)
            out += [f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w:.1f}" height="{rh:.1f}" rx="16" fill="#020617" stroke="rgba(148,163,184,0.5)"/>',
                    f'<text x="{x + card_w / 2:.1f}" y="{y + 32:.1f}" text-anchor="middle" font-family="{FONT}" font-size="15" fill="#9ca3af">{esc(cat["title"])}</text>']
            grid_w = per_row * tile + (per_row - 1) * tile_gap + 28
            gx = x + (card_w - grid_w) / 2
            for i, item in enumerate(cat['items']):
                r, c = divmod(i, per_row)
                tx = gx + c * (tile + tile_gap + 14)
                ty = y + 50 + r * (tile + label_h + tile_gap)
                out += [f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{tile}" height="{tile}" rx="12" fill="#0b1220" stroke="rgba(148,163,184,0.35)"/>',
                        embed(item['logo'], tx + 11, ty + 11, tile - 22)]
                label = item['label'].split(' (')[0]  # 'GCP (Google Cloud Platform)' -> 'GCP'
                lines = [label] if text_width(label, 11) <= tile + 12 else wrap(label, 10, tile + 12)[:2]
                size = 11 if len(lines) == 1 else 10
                for li, line in enumerate(lines):
                    out.append(f'<text x="{tx + tile / 2:.1f}" y="{ty + tile + 15 + li * 12:.1f}" text-anchor="middle" font-family="{FONT}" font-size="{size}" fill="#cbd5e1">{esc(line)}</text>')
        y += rh + GAP
    out.append('</svg>')
    (ASSETS / 'toolbox.svg').write_text('\n'.join(out))


def render_project_card(p: dict) -> str:
    W, H = 480, 128
    out = svg_open(W, H, f"{p['label']}: {p['description'] or p['url']}")
    out += [f'<rect x="22" y="24" width="80" height="80" rx="16" fill="#0b1220" stroke="rgba(37,99,235,0.7)"/>',
            embed(p['logo'], 36, 38, 52)]
    host = urlparse(p['url']).netloc.replace('www.', '') + urlparse(p['url']).path.rstrip('/')
    out.append(f'<text x="124" y="{54 if p["description"] else 62}" font-family="{FONT}" font-size="22" font-weight="700" fill="#e5e7eb">{esc(p["label"])}</text>')
    y = 80
    lines = wrap(p['description'], 15, W - 150)
    if len(lines) > 1:
        lines = [lines[0].rstrip('.,') + '…']
    for line in lines:
        out.append(f'<text x="124" y="{y}" font-family="{FONT}" font-size="15" fill="#cbd5e1">{esc(line)}</text>')
        y += 22
    out += [icon('link', 132, (102 if p['description'] else 88) - 5, 15, '#60a5fa'),
            f'<text x="146" y="{102 if p["description"] else 88}" font-family="{MONO}" font-size="13" fill="#60a5fa">{esc(host)}</text>',
            '</svg>']
    name = f"projects/{p['id']}.svg"
    (ASSETS / name).write_text('\n'.join(out))
    return name


# ---------------------------------------------------------------- README

def section(readme: str, key: str, body: str) -> str:
    start, end = f'<!-- {key}:START -->', f'<!-- {key}:END -->'
    if start not in readme or end not in readme:
        die(f'README is missing the {key} markers')
    pre, rest = readme.split(start, 1)
    _, post = rest.split(end, 1)
    return f'{pre}{start}\n{body.strip()}\n{end}{post}'


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--portfolio', required=True, type=Path)
    ap.add_argument('--skills', required=True, type=Path)
    args = ap.parse_args()

    cfg = json.loads((ROOT / 'profile.json').read_text())
    toolbox = read_toolbox(args.portfolio)
    projects = read_projects(args.portfolio, cfg.get('project_descriptions', {}))
    skills = read_claude_skills(args.skills)

    (ASSETS / 'projects').mkdir(parents=True, exist_ok=True)
    for old in ASSETS.glob('link-*.svg'):
        old.unlink()
    for old in (ASSETS / 'projects').glob('*.svg'):
        old.unlink()

    render_header(cfg)
    render_toolbox(toolbox)

    links = '\n'.join(
        f'  <a href="{esc(l["url"])}"><img src="assets/{render_link_pill(i, l["label"], l.get("primary", False))}" alt="{esc(l["label"])}" height="34"></a>'
        for i, l in enumerate(cfg['links']))
    header = f'''<p align="center">
  <a href="https://tomerchermesh.com"><img src="assets/header.svg" alt="{esc(cfg["name"])}, {esc(cfg["headline"].title())}" width="100%"></a>
</p>

<p align="center">
{links}
</p>'''

    market = skills[0]['marketplace'] if skills else ''
    cards = '\n'.join(
        f'  <a href="{SKILLS_REPO}/tree/main/plugins/{s["name"]}"><img src="{SKILLS_RAW}/assets/{s["name"]}-card.svg" alt="{esc(s["name"])}: {esc(s["description"])}" width="620"></a><br>'
        for s in skills if s['has_card'])
    rows = '\n'.join(
        f'| [**{s["name"]}**]({SKILLS_REPO}/tree/main/plugins/{s["name"]}) | {esc(s["description"])} | `{s["version"]}` | [ZIP]({SKILLS_REPO}/releases/latest/download/{s["name"]}.zip) |'
        for s in skills)
    claude = f'''## 🧩 Claude Skills

<p align="center">
  <a href="{SKILLS_REPO}"><img src="{SKILLS_RAW}/assets/banner.svg" alt="Claude Skills: a plugin marketplace by Tomer Chermesh" width="100%"></a>
</p>

Skills I build and use every day with Claude, published as a **plugin marketplace**. Add it once to get every skill and its updates.

<p align="center">
{cards}
  <a href="{SKILLS_REPO}#install"><img src="{SKILLS_RAW}/assets/btn-install.svg" alt="Install via marketplace" height="42"></a>
  &nbsp;
  <a href="{SKILLS_REPO}/releases/latest"><img src="{SKILLS_RAW}/assets/btn-download.svg" alt="Download ZIP" height="42"></a>
</p>

| Skill | What it does | Version | Download |
| :- | :- | :-: | :-: |
{rows}

In the Claude app: **Plugins → Add marketplace → `TomerChermesh/claude-skills`**. In Claude Code: `/plugin install <skill>@{market}`.'''

    cells = []
    for p in projects:
        cells.append(f'<a href="{esc(p["url"])}"><img src="assets/{render_project_card(p)}" alt="{esc(p["label"])}" width="49%"></a>')
    project_html = '\n'.join(cells)
    projects_md = f'''## 📁 Projects

<p align="center">
{project_html}
</p>'''

    toolbox_md = f'''## 🛠️ Toolbox

<p align="center">
  <img src="assets/toolbox.svg" alt="Toolbox: {esc(', '.join(i['label'] for c in toolbox for i in c['items']))}" width="100%">
</p>'''

    readme_path = ROOT / 'README.md'
    readme = readme_path.read_text()
    for key, body in [('HEADER', header), ('CLAUDE-SKILLS', claude), ('PROJECTS', projects_md), ('TOOLBOX', toolbox_md)]:
        readme = section(readme, key, body)
    readme_path.write_text(readme)
    print(f'✓ {sum(len(c["items"]) for c in toolbox)} tools in {len(toolbox)} categories, {len(projects)} projects, {len(skills)} Claude skill(s)')


if __name__ == '__main__':
    main()
