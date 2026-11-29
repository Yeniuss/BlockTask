#!/usr/bin/env python3
"""Build both deliverables from src/blocks.html (the locked, source-of-truth file).

dist/blocks.html          -> copy for Home Assistant /config/www (has the CSP meta tag)
dist/blocks-preview.html  -> same file with the CSP meta tag removed, for chat/artifact previews

The preview copy has no CSP, so this check is the only thing stopping a network
reference from shipping there. It errs on the side of refusing.
"""
import re, pathlib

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
    print("built dist/blocks.html and dist/blocks-preview.html; no external references")

if __name__ == "__main__":
    main()
