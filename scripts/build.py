#!/usr/bin/env python3
"""Bundle src/index.source.html into a minimal index.html + hashed minified CSS/JS assets."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_FILE = ROOT / "src" / "index.source.html"
ASSETS_DIR = ROOT / "assets"
OUT_HTML = ROOT / "index.html"


def minify_css(css: str) -> str:
    """Safely strip CSS comments and collapse excess whitespace without breaking expressions."""
    out: list[str] = []
    i = 0
    n = len(css)
    in_str: str | None = None
    while i < n:
        ch = css[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(css[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ("'", '"'):
            in_str = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and css[i + 1] == "*":
            end = css.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        out.append(ch)
        i += 1

    cleaned = "".join(out)
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\s*([{}:;,])\s*", r"\1", cleaned)
    cleaned = re.sub(r";}", "}", cleaned)
    return cleaned.strip()


def minify_js(js: str) -> str:
    """Strip JS comments outside string/template literals and compact whitespace."""
    out: list[str] = []
    i = 0
    n = len(js)
    in_str: str | None = None

    while i < n:
        ch = js[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(js[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue

        if ch in ("'", '"', "`"):
            in_str = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n:
            nxt = js[i + 1]
            if nxt == "/":
                nl = js.find("\n", i + 2)
                i = n if nl == -1 else nl
                continue
            if nxt == "*":
                end = js.find("*/", i + 2)
                i = n if end == -1 else end + 2
                continue

        out.append(ch)
        i += 1

    lines = [line.strip() for line in "".join(out).splitlines() if line.strip()]
    return "\n".join(lines)


def strip_html_comments(html: str) -> str:
    """Remove HTML comments and collapse blank lines cleanly."""
    no_comments = re.sub(r"<!--[\s\S]*?-->", "", html)
    lines = [line.strip() for line in no_comments.splitlines() if line.strip()]
    return "\n".join(lines)


def main() -> None:
    src = SRC_FILE.read_text(encoding="utf-8")

    style_match = re.search(r"<style>([\s\S]*?)</style>", src)
    if not style_match:
        raise RuntimeError("Could not find inline <style> block in src/index.source.html")
    css_min = minify_css(style_match.group(1))

    ld_match = re.search(
        r'<script type="application/ld\+json">([\s\S]*?)</script>', src
    )
    if not ld_match:
        raise RuntimeError("Could not find JSON-LD block in src/index.source.html")
    ld_json = json.dumps(json.loads(ld_match.group(1)), separators=(",", ":"))

    body_match = re.search(r"<body[^>]*>([\s\S]*?)</body>", src)
    if not body_match:
        raise RuntimeError("Could not find <body> block in src/index.source.html")
    body_raw = body_match.group(1)

    # Extract main inline script inside body (excluding external aos.js tag)
    script_matches = list(re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", body_raw))
    if not script_matches:
        raise RuntimeError("Could not find inline <script> block in <body>")
    js_raw = "\n".join(m.group(1) for m in script_matches)

    # Remove all script tags (including aos.js and inline scripts) from body HTML template
    body_html = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", body_raw)
    body_html_min = strip_html_comments(body_html)

    js_min = minify_js(js_raw)

    # Wrap DOM hydration + application script in a clean IIFE and expose inline onclick handlers
    bundle_js = (
        "(function(){\n"
        f"const _ld=document.createElement('script');_ld.type='application/ld+json';_ld.textContent={json.dumps(ld_json)};document.head.appendChild(_ld);\n"
        f"const _root=document.getElementById('root');if(_root){{_root.innerHTML={json.dumps(body_html_min)};}}\n"
        f"{js_min}\n"
        "window.prevAristaSlide=prevAristaSlide;window.nextAristaSlide=nextAristaSlide;\n"
        "window.prevDiagramSlide=prevDiagramSlide;window.nextDiagramSlide=nextDiagramSlide;\n"
        "window.prevFlukeSlide=prevFlukeSlide;window.nextFlukeSlide=nextFlukeSlide;\n"
        "window.prevImplSlide=prevImplSlide;window.nextImplSlide=nextImplSlide;\n"
        "window.prevSophosSlide=prevSophosSlide;window.nextSophosSlide=nextSophosSlide;\n"
        "window.copyDiscordTag=copyDiscordTag;\n"
        "window.addEventListener('load',function(){if(window.AOS){AOS.refreshHard();}});\n"
        "})();"
    )

    css_hash = hashlib.sha256(css_min.encode("utf-8")).hexdigest()[:8]
    js_hash = hashlib.sha256(bundle_js.encode("utf-8")).hexdigest()[:8]

    for old in ASSETS_DIR.glob("index-*.css"):
        old.unlink()
    for old in ASSETS_DIR.glob("index-*.js"):
        old.unlink()

    css_name = f"index-{css_hash}.css"
    js_name = f"index-{js_hash}.js"
    (ASSETS_DIR / css_name).write_text(css_min, encoding="utf-8")
    (ASSETS_DIR / js_name).write_text(bundle_js, encoding="utf-8")

    html_shell = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Shijin P S - Cybersecurity Portfolio</title>
    <meta name="description" content="Official portfolio of Shijin P S &mdash; Cybersecurity Professional, VAPT, Network Security &amp; Cloud Security Specialist." />
    <meta name="author" content="Shijin P S" />
    <meta name="referrer" content="strict-origin-when-cross-origin" />
    <link rel="icon" type="image/svg+xml" href="assets/images/favicon.svg" />
    <link rel="icon" type="image/png" sizes="32x32" href="assets/images/favicon-32x32.png" />
    <link rel="icon" href="favicon.ico" sizes="any" />
    <link rel="apple-touch-icon" sizes="180x180" href="assets/images/apple-touch-icon.png" />

    <meta property="og:title" content="Shijin P S - Cybersecurity Portfolio" />
    <meta property="og:description" content="Official portfolio of Shijin P S &mdash; Cybersecurity Professional, VAPT, Network Security &amp; Cloud Security Specialist." />
    <meta property="og:type" content="website" />
    <meta name="twitter:card" content="summary_large_image" />

    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Fira+Code:wght@400;500;700&family=Playfair+Display:wght@400;500;600;700&display=swap" rel="stylesheet" />
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" />
    <link href="https://unpkg.com/aos@2.3.1/dist/aos.css" rel="stylesheet" />
    <link rel="stylesheet" href="assets/{css_name}" />

    <script src="https://cdn.tailwindcss.com"></script>
    <script defer src="https://unpkg.com/aos@2.3.1/dist/aos.js"></script>
    <script defer src="assets/{js_name}"></script>
  </head>
  <body class="antialiased">
    <div id="root"></div>
  </body>
</html>
"""
    OUT_HTML.write_text(html_shell, encoding="utf-8")
    print(f"Built index.html ({len(html_shell.splitlines())} lines), assets/{css_name} ({len(css_min)} bytes), assets/{js_name} ({len(bundle_js)} bytes)")


if __name__ == "__main__":
    main()
