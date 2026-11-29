#!/usr/bin/env python3
"""Build both deliverables from src/blocks.html (the locked, source-of-truth file).

dist/blocks.html          -> copy for Home Assistant /config/www (has the CSP meta tag)
dist/blocks-preview.html  -> same file with the CSP meta tag removed, for chat/artifact previews
"""
import re, pathlib
root = pathlib.Path(__file__).parent
src = (root / "src/blocks.html").read_text(encoding="utf-8")
assert "Content-Security-Policy" in src, "source must keep the CSP meta tag"
(root / "dist").mkdir(exist_ok=True)
(root / "dist/blocks.html").write_text(src, encoding="utf-8")
preview = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n?', "", src)
assert preview != src
(root / "dist/blocks-preview.html").write_text(preview, encoding="utf-8")
bad = re.findall(r"https?://|fetch\(|XMLHttpRequest|WebSocket|sendBeacon|<script src|<link[^>]+href=\"(?!data:)", src)
assert not bad, f"external reference found: {bad}"
print("built dist/blocks.html and dist/blocks-preview.html; no external references")
