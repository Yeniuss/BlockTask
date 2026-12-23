#!/usr/bin/env python3
"""Build both deliverables from src/blocks.html (the locked, source-of-truth file).

dist/blocks.html          -> copy for Home Assistant /config/www (has the CSP meta tag)
dist/blocks-preview.html  -> same file with the CSP meta tag removed, for chat/artifact previews
index.html                -> the GitHub Pages copy, installable as an app: links manifest.webmanifest
                             and registers sw.js, which keeps the app cached for offline use.
icon-192.png, icon-512.png -> the app icons, drawn here with the standard library.

The preview copy has no CSP, so this check is the only thing stopping a network
reference from shipping there. It errs on the side of refusing.
"""
import re, pathlib, struct, zlib

# Anything that could reach the network: absolute or protocol-relative URLs, network
# APIs, elements and CSS that load resources, and script-driven navigation.
EXTERNAL = re.compile(
    r"https?://|//[a-z0-9-]+(?:\.[a-z0-9-]+)+[/\"']"
    r"|\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|RTCPeerConnection|\bimport\s*\("
    r"|\bnew\s+(?:Image|Audio|Worker|SharedWorker)\b|serviceWorker|window\.open\s*\("
    r"|<(?:script|img|iframe|frame|audio|video|source|track|embed|object|base)\b[^>]*\s(?:src|href|data|srcset)\s*="
    r"|<link[^>]+href=\"(?!data:)|@import|(?<![\w.$])url\(\s*['\"]?(?!data:)",
    re.I)

def external_refs(text):
    return [m.group(0) for m in EXTERNAL.finditer(text)]

# The Pages copy is the only place the app may name other files: its own manifest, icons and
# service worker, all relative so they work under the /BlockTask/ project-pages path.
PAGES_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; "
             "font-src data:; connect-src 'none'; manifest-src 'self'; worker-src 'self'; form-action 'none'; base-uri 'none'")
PAGES_HEAD = """<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icon-192.png">
<link rel="apple-touch-icon" href="icon-192.png">
<meta name="theme-color" content="#EEF1F5" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#12161F" media="(prefers-color-scheme: dark)">
<script>if('serviceWorker' in navigator)addEventListener('load',function(){navigator.serviceWorker.register('sw.js').catch(function(){})})</script>
"""

def pages_copy(src):
    out = re.sub(r'(<meta http-equiv="Content-Security-Policy" content=")[^"]*', lambda m: m.group(1) + PAGES_CSP, src, count=1)
    out = out.replace('<link rel="icon" href="data:,">\n', PAGES_HEAD, 1)
    assert PAGES_HEAD in out and PAGES_CSP in out, "Pages copy: head tags not injected"
    return out

def png(size):
    # App icon: four rounded blocks in the app's colours on its dark background. Everything sits
    # inside the middle 64%, so Android's maskable crop never cuts a block.
    bg, cols = (0x12, 0x16, 0x1F), [(0x6C, 0x9A, 0xF5), (0x3F, 0xC3, 0x9C), (0xF2, 0xB3, 0x3D), (0xF2, 0x73, 0x6F)]
    m, gap = size * 0.18, size * 0.04
    cell = (size - 2 * m - gap) / 2; r = cell * 0.18
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            c = bg
            for i, col in enumerate(cols):
                x0 = m + (i % 2) * (cell + gap); y0 = m + (i // 2) * (cell + gap)
                dx = max(x0 + r - (x + .5), 0, (x + .5) - (x0 + cell - r))
                dy = max(y0 + r - (y + .5), 0, (y + .5) - (y0 + cell - r))
                if x0 <= x + .5 <= x0 + cell and y0 <= y + .5 <= y0 + cell and dx * dx + dy * dy <= r * r:
                    c = col; break
            row += bytes(c)
        rows.append(bytes(row))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))

def main():
    root = pathlib.Path(__file__).parent
    src = (root / "src/blocks.html").read_text(encoding="utf-8")
    assert "Content-Security-Policy" in src, "source must keep the CSP meta tag"
    bad = external_refs(src)
    assert not bad, f"external reference found: {bad}"
    (root / "dist").mkdir(exist_ok=True)
    (root / "dist/blocks.html").write_text(src, encoding="utf-8")
    preview = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n?', "", src)
    assert preview != src
    (root / "dist/blocks-preview.html").write_text(preview, encoding="utf-8")
    (root / "index.html").write_text(pages_copy(src), encoding="utf-8")
    for n in (192, 512):
        (root / f"icon-{n}.png").write_bytes(png(n))
    print("built dist/blocks.html, dist/blocks-preview.html, index.html and icons; no external references in the app")

if __name__ == "__main__":
    main()
