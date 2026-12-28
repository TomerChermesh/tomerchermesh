#!/usr/bin/env python3
"""Builds the GitHub profile README and its artwork.

Sources of truth (nothing here is maintained by hand except profile.json):
  - Toolbox, Projects and the header's icons: the portfolio site's code (TomerChermesh/portfolio)
  - Icon shapes: the @mui/icons-material package the site uses
  - Claude Skills:        the marketplace catalog (TomerChermesh/claude-skills)

Usage: python3 scripts/build_profile.py --portfolio PATH --skills PATH --icons PATH/node_modules/@mui/icons-material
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

ICONS_DIR: Path = Path()  # set from --icons


def mui_icon(icons_dir: Path, name: str) -> str:
    """SVG elements of a Material icon, read from the installed @mui/icons-material package (24x24 viewBox)."""
    src_file = icons_dir / f'{name}.js'
    if not src_file.is_file():
        die(f'Icon {name} not found in {icons_dir}')
    src = src_file.read_text()
    body = src[src.index('_default'):]
    out = []
    for tag, attrs in re.findall(r'jsx\)\("(path|circle|rect|ellipse)",\s*\{(.*?)\}', body, re.S):
        pairs = ' '.join(f'{k}="{v}"' for k, v in re.findall(r'(\w+):\s*"([^"]*)"', attrs) if k in ('d', 'cx', 'cy', 'r', 'x', 'y', 'width', 'height', 'rx', 'ry', 'opacity'))
        out.append(f'<{tag} {pairs}/>')
    if not out:
        die(f'Could not read the shape of icon {name}')
    return ''.join(out)


def place_icon(svg_elements: str, cx: float, cy: float, size: float, fill: str) -> str:
    s = size / 24
    return f'<g fill="{fill}" transform="translate({cx - size / 2:.1f} {cy - size / 2:.1f}) scale({s:.4f})">{svg_elements}</g>'


def die(msg: str) -> None:
    print(f'✗ {msg}', file=sys.stderr)
    sys.exit(1)


def esc(text: str) -> str:
    return html.escape(text, quote=True)


MIME = {'.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


def embed(svg_path: Path, x: float, y: float, size: float, extra: str = '') -> str:
    """Inline a logo (SVG or raster) as a data URI, so it renders inside an <img> on GitHub."""
    data = base64.b64encode(svg_path.read_bytes()).decode()
    mime = MIME.get(svg_path.suffix.lower(), 'image/svg+xml')
    return f'<image x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" href="data:{mime};base64,{data}" preserveAspectRatio="xMidYMid meet"{extra}/>'


def text_width(text: str, size: float, factor: float = 0.56) -> float:
    """Rough width of system-ui text. 0.56 is safe for short labels; 0.5 fits mixed-case sentences."""
    return len(text) * size * factor


def wrap(text: str, size: float, width: float, factor: float = 0.56) -> list[str]:
    lines, line = [], ''
    for word in text.split():
        candidate = f'{line} {word}'.strip()
        if text_width(candidate, size, factor) > width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    return lines + ([line] if line else [])


# ---------------------------------------------------------------- sources

def import_map(source: str, base: Path) -> dict[str, Path]:
    """`import X from '../assets/a.svg'` -> {X: path} (also .png, .webp, .jpg)"""
    return {m[0]: (base / m[1]).resolve() for m in re.findall(r"import\s+(\w+)\s+from\s+'([^']+\.(?:svg|png|webp|jpe?g))'", source)}


def read_home_icons(portfolio: Path, icons_dir: Path) -> tuple[str, list[str]]:
    """The exact icons of the site's home orbit, in the site's order, plus its center icon."""
    home = (portfolio / 'src/components/HomeBubbleGraph.tsx').read_text()
    graph = (portfolio / 'src/components/BubbleGraph.tsx').read_text()
    imports = dict(re.findall(r"import\s+(\w+)\s+from\s+'@mui/icons-material/(\w+)'", home))
    order = re.findall(r"icon:\s*<(\w+)", home)
    if not order or any(c not in imports for c in order):
        die('Could not read the home bubble icons from HomeBubbleGraph.tsx')
    center = re.search(r"import\s+\w+\s+from\s+'@mui/icons-material/(\w+)'", graph)
    if not center:
        die('Could not read the center icon from BubbleGraph.tsx')
    return mui_icon(icons_dir, center.group(1)), [mui_icon(icons_dir, imports[c]) for c in order]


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


def read_projects(portfolio: Path, descriptions: dict[str, str], hidden: frozenset[str] = frozenset()) -> list[dict]:
    """The site's Projects page, in its order, from src/constants/projects.ts"""
    src_path = portfolio / 'src/constants/projects.ts'
    source = src_path.read_text()
    links = dict(re.findall(r"export const (\w+): string = '([^']+)'", (portfolio / 'src/constants/links.ts').read_text()))
    logo_files = import_map(source, src_path.parent)
    body = source[source.index('export const PROJECTS'):]

    def value(block: str, key: str) -> str | None:
        m = re.search(rf"\n\s*{key}:\s*(?:'((?:[^'\\]|\\.)*)'|(\w+))", block)
        if not m:
            return None
        if m.group(1) is not None:
            return m.group(1).replace("\\'", "'")
        return links.get(m.group(2))

    projects = []
    for block in ("\n" + b for b in re.split(r"\n    \{\n", body)[1:]):
        pid, name = value(block, 'id'), value(block, 'name')
        icon = re.search(r"\n\s*icon:\s*(\w+)", block)
        url, repo = value(block, 'url'), value(block, 'repo')
        if not (pid and name and icon and icon.group(1) in logo_files and (url or repo)):
            die(f'Could not read a project from projects.ts near {block[:40]!r} — did its format change?')
        link = url or repo
        if link.startswith('/'):
            link = 'https://tomerchermesh.com' + link
        full = value(block, 'description') or ''
        if pid in hidden:
            continue
        projects.append({
            'id': pid,
            'label': name,
            'url': link,
            'logo': logo_files[icon.group(1)],
            'tile': 'iconIsTile: true' in block,
            'description': descriptions.get(pid) or full.split('. ')[0].rstrip('.'),
        })
    if not projects:
        die('No projects found in projects.ts')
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


def render_header(cfg: dict, center_icon: str, ring_icons: list[str]) -> None:
    """Banner with the same orbit as the site's home page: same icons, same order, same starting angle."""
    W, H = 1280, 360
    cx, cy, R = 1010, 180, 122
    out = svg_open(W, H, f"{cfg['name']}, {cfg['headline'].title()}")
    out += [f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="rgba(37,99,235,0.18)" stroke-dasharray="3 7"/>',
            f'<circle cx="{cx}" cy="{cy}" r="100" fill="url(#glow)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="64" fill="#020617" stroke="rgba(96,165,250,0.9)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="48" fill="url(#ring)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="43" fill="url(#core)"/>',
            place_icon(center_icon, cx, cy, 56, '#e5e7eb')]
    for i, shape in enumerate(ring_icons):
        a = 2 * math.pi * i / len(ring_icons) - math.pi / 2  # same formula as BubbleGraph.tsx
        x, y = cx + R * math.cos(a), cy + R * math.sin(a)
        out += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="26" fill="#020617" stroke="rgba(37,99,235,0.7)"/>',
                place_icon(shape, x, y, 22, '#cbd5e1')]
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
    if p.get('tile'):
        # A real app icon: shown whole, with rounded corners like on a phone
        out += [f'<clipPath id="tile-{p["id"]}"><rect x="22" y="24" width="80" height="80" rx="18"/></clipPath>',
                embed(p['logo'], 22, 24, 80, f' clip-path="url(#tile-{p["id"]})"'),
                '<rect x="22" y="24" width="80" height="80" rx="18" fill="none" stroke="rgba(148,163,184,0.35)"/>']
    else:
        out += [f'<rect x="22" y="24" width="80" height="80" rx="16" fill="#0b1220" stroke="rgba(37,99,235,0.7)"/>',
                embed(p['logo'], 36, 38, 52)]
    host = urlparse(p['url']).netloc.replace('www.', '') + urlparse(p['url']).path.rstrip('/')
    out.append(f'<text x="124" y="{54 if p["description"] else 62}" font-family="{FONT}" font-size="22" font-weight="700" fill="#e5e7eb">{esc(p["label"])}</text>')
    y = 80
    lines = wrap(p['description'], 15, W - 150, factor=0.5)
    if len(lines) > 1:
        lines = [lines[0].rstrip('.,') + '…']
    for line in lines:
        out.append(f'<text x="124" y="{y}" font-family="{FONT}" font-size="15" fill="#cbd5e1">{esc(line)}</text>')
        y += 22
    out += [place_icon(mui_icon(ICONS_DIR, 'Link'), 132, (102 if p['description'] else 88) - 5, 16, '#60a5fa'),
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
    ap.add_argument('--icons', required=True, type=Path, help='path to node_modules/@mui/icons-material')
    args = ap.parse_args()

    cfg = json.loads((ROOT / 'profile.json').read_text())
    toolbox = read_toolbox(args.portfolio)
    projects = read_projects(args.portfolio, cfg.get('project_descriptions', {}), frozenset(cfg.get('hidden_projects', [])))
    skills = read_claude_skills(args.skills)

    (ASSETS / 'projects').mkdir(parents=True, exist_ok=True)
    for old in ASSETS.glob('link-*.svg'):
        old.unlink()
    for old in (ASSETS / 'projects').glob('*.svg'):
        old.unlink()

    global ICONS_DIR
    ICONS_DIR = args.icons
    center_icon, ring_icons = read_home_icons(args.portfolio, args.icons)
    render_header(cfg, center_icon, ring_icons)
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
