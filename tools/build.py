"""Rebuild the "作ったもの" and "いま" sections of index.html from content/*.json.

Usage: python tools/build.py

Each section is replaced between its markers (<!-- works:start --> ... <!-- works:end -->,
<!-- now:start --> ... <!-- now:end -->). Everything else in index.html is left untouched.
"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
SIZES = {"l": 52, "m": 36, "s": 32}  # icon sizes inside the 160 x 100 scene
GAP = 6                               # space between neighbouring icons in a scene
COLORS = range(1, 9)                  # scene colour slots s1..s8 defined in style.css
CONNECTORS = {"arrow", "handoff"}     # flow items drawn as small connectors between steps
NUDGE_Y = {"robot": 2}                # icons whose drawing sits high in its box, moved down (scene units)

CATEGORIES = {
    "ai": ("AI・エージェント", "spark"),
    "iot": ("スマートホーム・IoT", "cloud"),
    "web": ("Web・ツール", "code"),
}


def icon(name, cls="ic"):
    return f'<svg class="{cls}"><use href="#i-{name}"/></svg>'


def scene(items):
    # lay the icons out side by side and centre the group in the 160 x 100 frame
    if any(name in CONNECTORS for name, _ in items):
        sys.exit("scene must not use arrow/handoff: connectors belong in the flow, not the illustration")
    total = sum(SIZES[s] for _, s in items) + GAP * (len(items) - 1)
    if total > 150:
        sys.exit(f"scene is too wide ({total} > 150): use fewer or smaller icons")
    x = (160 - total) / 2
    uses = []
    for name, s in items:
        w = SIZES[s]
        y = 50 - w / 2 + NUDGE_Y.get(name, 0)
        uses.append(f'<use href="#i-{name}" x="{x:g}" y="{y:g}" width="{w}" height="{w}"/>')
        x += w + GAP
    return ('<svg class="scene" viewBox="0 0 160 100" aria-hidden="true"><rect width="160" height="100" rx="14"/>'
            + "".join(uses) + "</svg>")


def flow(steps):
    # a connector is kept together with the step after it, so a wrapped line starts with the arrow
    # instead of leaving it dangling at the end of the previous line
    out, pending = [], ""
    for step in steps:
        if step in CONNECTORS:
            pending = icon("arrow" if step == "arrow" else "handoff", "ic ar")
        else:
            name, label = step.split(":", 1)
            chip = f"<span>{icon(name)}{html.escape(label)}</span>"
            out.append(f'<span class="g">{pending}{chip}</span>' if pending else chip)
            pending = ""
    return '<p class="flow">' + "".join(out) + "</p>"


def code_link(w, hidden=False):
    # only public repositories get a link; the copy in the looping slider stays clickable but out of the tab order
    url = w.get("repo", "")
    if not url:
        return ""
    if not re.fullmatch(r"https://github\.com/makiryk/[\w.-]+", url):
        sys.exit(f'{w["name"]}: repo must be https://github.com/makiryk/NAME')
    tab = ' tabindex="-1"' if hidden else ""
    return (f'          <a class="code" href="{url}" aria-label="{html.escape(w["name"])}のコード（GitHub）"{tab}>'
            f'{icon("code")}コード</a>\n')


def work(w, show_cat=False, hidden=False):
    if w["color"] not in COLORS:
        sys.exit(f'{w["name"]}: color must be 1-8')
    badge = f' <span class="badge">{html.escape(w["badge"])}</span>' if w.get("badge") else ""
    cat_tag = ""
    if show_cat and w.get("category") in CATEGORIES:
        label, symbol = CATEGORIES[w["category"]]
        cat_tag = f'        <span class="cat-pill">{icon(symbol, "ic")}{html.escape(label)}</span>\n'
    return (f'      <li class="work s{w["color"]}">\n'
            f'{cat_tag}'
            f'        {scene(w["scene"])}\n'
            f'        <div>\n'
            f'          <h3>{html.escape(w["name"])}{badge}</h3>\n'
            f'          <p class="desc">{html.escape(w["desc"])}</p>\n'
            f'          {flow(w["flow"])}\n'
            f'{code_link(w, hidden)}'
            f'        </div>\n'
            f'      </li>')


def works_section(works):
    if any(type(w.get("featured")) is not bool or
           w.get("category") not in CATEGORIES for w in works):
        sys.exit("each work needs a boolean featured and a known category")
    featured = [w for w in works if w["featured"]]
    if len(featured) != 4:
        sys.exit("exactly four featured works are required")
    out = ['    <ul class="works featured" aria-label="主な作品">',
           "\n".join(work(w, show_cat=False) for w in featured),
           '    </ul>']

    slider_works = []
    for cat_key in ("ai", "iot", "web"):
        for w in works:
            if not w["featured"] and w["category"] == cat_key:
                slider_works.append(w)

    slider_cards = "\n".join(work(w, show_cat=True) for w in slider_works)
    slider_copy = "\n".join(work(w, show_cat=True, hidden=True) for w in slider_works)
    out.extend([
        '    <div class="works-slider-wrap">',
        '      <div class="works-slider" tabindex="0" role="region" aria-label="その他の作品" aria-describedby="slider-help">',
        '        <div class="works-track">',
        f'          <ul class="works-group">\n{slider_cards}\n          </ul>',
        f'          <ul class="works-group" aria-hidden="true">\n{slider_copy}\n          </ul>',
        '        </div>',
        '      </div>',
        '    </div>',
        '    <p class="sr" id="slider-help">ホバーまたはフォーカスで停止。左右キーまたはスワイプでスクロールできます。</p>'
    ])
    return "\n".join(out)


def now(n):
    return (f'    <p class="now"><span class="dot" aria-hidden="true"></span>'
            f'{icon(n["icon"])}{html.escape(n["text"])}</p>')


def replace(src, key, body):
    pattern = re.compile(rf"(<!-- {key}:start -->).*?(<!-- {key}:end -->)", re.S)
    if not pattern.search(src):
        sys.exit(f"markers for '{key}' not found in index.html")
    return pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", src)


def main():
    src = INDEX.read_text(encoding="utf-8")
    known = set(re.findall(r'<symbol id="i-([\w-]+)"', src))
    works = json.loads((ROOT / "content" / "works.json").read_text(encoding="utf-8"))
    nows = json.loads((ROOT / "content" / "now.json").read_text(encoding="utf-8"))

    used = {n for w in works for n, _ in w["scene"]}
    used |= {s.split(":", 1)[0] for w in works for s in w["flow"] if s not in CONNECTORS}
    used |= {n["icon"] for n in nows}
    missing = sorted(used - known)
    if missing:
        sys.exit(f"unknown icons: {', '.join(missing)} (add a <symbol id=\"i-NAME\"> to index.html first)")

    src = replace(src, "works", works_section(works))
    src = replace(src, "now", '    <div class="nows">\n' + "\n".join(now(n) for n in nows) + "\n    </div>")
    INDEX.write_text(src, encoding="utf-8", newline="\n")
    print(f"built {len(works)} works, {len(nows)} now items")


if __name__ == "__main__":
    main()
