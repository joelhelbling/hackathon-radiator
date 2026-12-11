"""Work out what an uploaded file is by looking at its bytes.

Agents get Content-Type headers and file extensions wrong, so the bytes are
the authority. Returns (kind, mime, extension) or None for anything that is
not a single browser-displayable file we accept.
"""
import re

HTML = ("html", "text/html", "html")
SVG = ("image", "image/svg+xml", "svg")


def sniff(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image", "image/png", "png")
    if data.startswith(b"\xff\xd8\xff"):
        return ("image", "image/jpeg", "jpg")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ("image", "image/gif", "gif")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image", "image/webp", "webp")
    return _sniff_text(data)


def _sniff_text(data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    # Skip a byte-order mark, whitespace, comments and any XML/doctype preamble
    # to find the first real tag.
    head = text[:4096].lstrip("﻿ \t\r\n")
    head = re.sub(r"^(?:<!--.*?-->\s*|<\?xml.*?\?>\s*|<!DOCTYPE[^>]*>\s*)+", "",
                  head, flags=re.S | re.I)
    first_tag = re.match(r"<([a-zA-Z][a-zA-Z0-9:-]*)", head)
    if first_tag and first_tag.group(1).lower() == "svg":
        return SVG
    if re.search(r"<(?:!doctype\s+html|html|head|body|style|script|div|main|canvas|svg|h1|p)\b",
                 text[:65536], flags=re.I):
        return HTML
    return None
