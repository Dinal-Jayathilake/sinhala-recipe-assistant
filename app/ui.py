"""Presentation helpers for the templates (ADR-0012, docs/visual-design.md).

`install(app, tpl)` registers Jinja filters and globals, the inline SVG icon set, friendly HTML 404 pages
(Sinhala for a chef link, English elsewhere), gzip for text responses and long-lived caching for
versioned static files. Everything else passes through to FastAPI's default handlers unchanged.
"""
from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path

from fastapi.exception_handlers import http_exception_handler
from markupsafe import Markup, escape
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from . import store
from .english import english_view
from .units import step_flags

STATIC = Path(__file__).resolve().parent / "static"
FONT_VERSION = "3"  # bump when a file in static/fonts changes (app.css uses the same ?v=)

# ---------- icons ----------
# Lucide (ISC, lucide.dev) outline icons, drawn with currentColor; brand glyphs from Simple Icons (CC0).
# Only the shapes the app uses are kept. Rendered once per page as a <symbol> sprite and referenced with <use>.
_LUCIDE = {
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/>'
           '<path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/>'
           '<path d="m19.07 4.93-1.41 1.41"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "play": '<path d="M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z"/>',
    "pause": '<rect x="14" y="3" width="5" height="18" rx="1"/><rect x="5" y="3" width="5" height="18" rx="1"/>',
    "mic": '<path d="M12 19v3"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><rect x="9" y="2" width="6" height="13" rx="3"/>',
    "keyboard": '<path d="M10 8h.01"/><path d="M12 12h.01"/><path d="M14 8h.01"/><path d="M16 12h.01"/>'
                '<path d="M18 8h.01"/><path d="M6 8h.01"/><path d="M7 16h10"/><path d="M8 12h.01"/>'
                '<rect width="20" height="16" x="2" y="4" rx="2"/>',
    "send": '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937'
            'l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><path d="M16 3.128a4 4 0 0 1 0 7.744"/>'
             '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><circle cx="9" cy="7" r="4"/>',
    "arrow-left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
    "arrow-right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "chevron-left": '<path d="m15 18-6-6 6-6"/>',
    "list-ordered": '<path d="M10 12h11"/><path d="M10 18h11"/><path d="M10 6h11"/><path d="M4 10h2"/><path d="M4 6h1v4"/>'
                    '<path d="M6 18H4c0-1 2-2 2-3s-1-1.5-2-1"/>',
    "receipt": '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/>'
               '<path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8"/><path d="M12 17.5v-11"/>',
    "external": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    "copy": '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    "refresh": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>'
               '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "eye": '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/>'
           '<circle cx="12" cy="12" r="3"/>',
    "bulb": '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/>'
            '<path d="M9 18h6"/><path d="M10 22h4"/>',
    "headphones": '<path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1'
                  'a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3"/>',
    "spinner": '<path d="M21 12a9 9 0 1 1-6.219-8.56"/>',
    "pot": '<path d="M2 12h20"/><path d="M20 12v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8"/><path d="m4 8 16-4"/>'
           '<path d="m8.86 6.78-.45-1.81a2 2 0 0 1 1.45-2.43l1.94-.48a2 2 0 0 1 2.43 1.46l.45 1.8"/>',
    "flame": '<path d="M12 3q1 4 4 6.5t3 5.5a1 1 0 0 1-14 0 5 5 0 0 1 1-3 1 1 0 0 0 5 0c0-2-1.5-3-1.5-5q0-2 2.5-4"/>',
    "list": '<path d="M13 5h8"/><path d="M13 12h8"/><path d="M13 19h8"/><path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/>',
    "question": '<path d="M2.992 16.342a2 2 0 0 1 .094 1.167l-1.065 3.29a1 1 0 0 0 1.236 1.168l3.413-.998a2 2 0 0 1 1.099.092'
                ' 10 10 0 1 0-4.777-4.719"/><path d="M9 9.5a3 2.5 0 016 0c0 2-2 2-3 3.5"/><path d="M12 17h.01"/>',
    "circle-check": '<circle cx="12" cy="12" r="10"/><path d="m16 9-5.5 5.5L8 12"/>',
    "circle-x": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "lock": '<circle cx="12" cy="16" r="1"/><rect x="3" y="10" width="18" height="12" rx="2"/><path d="M7 10V7a5 5 0 0 1 10 0v3"/>',
    "swap": '<path d="m16 3 4 4-4 4"/><path d="M20 7H4"/><path d="m8 21-4-4 4-4"/><path d="M4 17h16"/>',
    "wifi-off": '<path d="M12 20h.01"/><path d="M8.5 16.429a5 5 0 0 1 7 0"/><path d="M5 12.859a10 10 0 0 1 5.17-2.69"/>'
                '<path d="M19 12.859a10 10 0 0 0-2.007-1.523"/><path d="M2 8.82a15 15 0 0 1 4.177-2.643"/>'
                '<path d="M22 8.82a15 15 0 0 0-11.288-3.764"/><path d="m2 2 20 20"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
            '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    "more": '<circle cx="12" cy="12" r="1"/><circle cx="12" cy="5" r="1"/><circle cx="12" cy="19" r="1"/>',
    "trash": '<path d="M10 11v6"/><path d="M14 11v6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>'
             '<path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    "ticket": '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/>'
              '<path d="M13 5v2"/><path d="M13 17v2"/><path d="M13 11v2"/>',
}
_BRANDS = {  # Simple Icons, CC0
    "whatsapp": '<path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164'
                '-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458'
                '.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612'
                '-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016'
                '-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227'
                ' 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347'
                'm-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51'
                '-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45'
                '-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142'
                ' 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821'
                ' 11.821 0 00-3.48-8.413Z"/>',
    "youtube": '<path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017'
               ' 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505'
               ' 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545'
               ' 15.568V8.432L15.818 12l-6.273 3.568z"/>',
}
_SOLID = {"play", "pause"}  # outline shapes that read better filled at button size

CHEF_ICONS = ("play", "pause", "mic", "keyboard", "send", "x", "check", "clock", "users", "arrow-left",
              "arrow-right", "external", "bulb", "spinner", "flame", "list", "list-ordered", "question", "alert",
              "wifi-off", "youtube", "pot", "eye", "sun", "moon", "arrow-up", "chevron-left")
SENDER_ICONS = ("play", "pause", "check", "arrow-left", "arrow-right", "external", "copy", "refresh", "alert",
              "spinner", "circle-check", "circle-x", "lock", "mic", "keyboard", "whatsapp", "youtube", "clock",
              "users", "x", "pot", "question", "bulb", "eye", "link", "arrow-up", "chevron-right", "receipt", "sun", "moon",
              "more", "trash")


def icon(name: str, cls: str = "") -> Markup:
    kind = "i-brand" if name in _BRANDS else ("i-solid" if name in _SOLID else "")
    return Markup(f'<svg class="i {kind} {escape(cls)}" aria-hidden="true" focusable="false">'
                  f'<use href="#i-{escape(name)}"/></svg>')


def theme_toggle(label: str) -> Markup:
    """Light/dark switch. Hidden until base.html's script shows it, so it never appears without JavaScript. The
    moon shows in light mode and the sun in dark mode (app.css)."""
    return Markup(f'<button class="theme-toggle" type="button" data-theme-toggle hidden aria-label="{escape(label)}"'
                  f' title="{escape(label)}">{icon("moon", "i-moon")}{icon("sun", "i-sun")}</button>')


def sprite(names) -> Markup:
    parts = []
    for n in names:
        body = _LUCIDE.get(n) or _BRANDS.get(n)
        if body:
            parts.append(f'<symbol id="i-{n}" viewBox="0 0 24 24">{body}</symbol>')
    return Markup('<svg xmlns="http://www.w3.org/2000/svg" style="display:none">' + "".join(parts) + "</svg>")


# ---------- doodles ----------
# Hand-drawn art (docs/visual-design.md): fills printed slightly off the line, a wobble on the ink and a fine grain.
# The filters must live in a rendered <svg> (not display:none), or browsers drop them.
_DOODLE_FILTERS = (
    '<filter id="wob" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.03" '
    'numOctaves="2" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="3.4" xChannelSelector="R" '
    'yChannelSelector="G"/></filter>'
    '<filter id="grain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency="0.85" '
    'numOctaves="2" stitchTiles="stitch" result="t"/><feColorMatrix in="t" type="matrix" values="0 0 0 0 0  0 0 0 0 0  '
    '0 0 0 0 0  0 0 0 -1.3 0.62" result="g"/><feComposite in="g" in2="SourceGraphic" operator="in" result="gm"/><feMerge>'
    '<feMergeNode in="SourceGraphic"/><feMergeNode in="gm"/></feMerge></filter>')
_LEAF = 'd="M0 0 C 6 -8, 20 -8, 26 0 C 20 8, 6 8, 0 0 Z"'
_LEAVES = "".join(f'<path transform="translate({x} {y}) rotate({r})" {_LEAF}/>' for x, y, r in
                  ((262, 234, -70), (272, 230, 18), (288, 223, -74), (297, 220, 12), (313, 214, -80), (321, 211, 6)))
_POT = (
    '<symbol id="d-pot" viewBox="0 0 360 260"><g transform="translate(6 5)" filter="url(#grain)">'
    '<circle cx="262" cy="70" r="46" style="fill:var(--d-2)"/>'
    '<path d="M88 140 C 88 224, 272 224, 272 140 Z" style="fill:var(--d-1)"/>'
    '<ellipse cx="180" cy="140" rx="86" ry="14" style="fill:var(--d-2)"/>'
    '<path d="M30 226 C 52 244, 104 246, 132 224 C 106 234, 64 232, 38 218 Z" style="fill:var(--d-1)"/>'
    '<path d="M60 212 C 82 226, 120 224, 140 206 C 118 214, 86 214, 66 204 Z" style="fill:var(--d-1)"/>'
    f'<g style="fill:var(--d-1)">{_LEAVES}'
    '<path transform="translate(150 138) rotate(-12)" d="M0 0 C 4 -5, 14 -5, 18 0 C 14 5, 4 5, 0 0 Z"/>'
    '<path transform="translate(196 136) rotate(10)" d="M0 0 C 4 -5, 14 -5, 18 0 C 14 5, 4 5, 0 0 Z"/></g></g>'
    '<g filter="url(#wob)" fill="none" style="stroke:var(--d-line)" stroke-width="3.2" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M88 140 C 88 224, 272 224, 272 140"/><ellipse cx="180" cy="140" rx="92" ry="17"/>'
    '<path d="M150 210 q30 10 60 0"/><path d="M146 118 c-12 -14 12 -22 0 -38 c-10 -12 8 -20 2 -30"/>'
    '<path d="M180 112 c-12 -16 14 -24 0 -42 c-10 -12 10 -22 2 -34"/><path d="M214 118 c-12 -14 12 -22 0 -38"/>'
    '<path d="M30 226 C 52 244, 104 246, 132 224 C 106 234, 64 232, 38 218 Z"/><path d="M132 224 c 8 -2 14 -8 16 -16"/>'
    '<path d="M60 212 C 82 226, 120 224, 140 206 C 118 214, 86 214, 66 204 Z"/><path d="M140 206 c 6 -3 10 -9 10 -15"/>'
    f'<path d="M246 244 C 270 226, 300 214, 340 206"/>{_LEAVES}<path d="M14 250 C 120 242, 240 254, 350 246"/></g>'
    '<g style="fill:var(--d-line)"><circle cx="112" cy="120" r="2.6"/><circle cx="250" cy="122" r="2.6"/>'
    '<circle cx="236" cy="100" r="2.2"/><circle cx="124" cy="98" r="2"/></g></symbol>')


def doodles() -> Markup:
    return Markup('<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" aria-hidden="true">'
                  f'<defs>{_DOODLE_FILTERS}</defs>{_POT}</svg>')


def pot_art(cls: str = "") -> Markup:
    return Markup(f'<svg class="pot-art {escape(cls)}" viewBox="0 0 360 260" aria-hidden="true" focusable="false">'
                  '<use href="#d-pot"/></svg>')


# ---------- audio clips: length and seek bar ----------
# The seek bar under each clip shows its length before anything has loaded (the players use preload="none"), so
# the length is read from the MP3 itself: the Xing/Info frame count when there is one, else size over bitrate.
_BR = {1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
       2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
_SR = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}  # by the header's version bits
_lengths: dict[tuple, float | None] = {}


def mp3_seconds(path) -> float | None:
    """Length of an MP3 (MPEG audio layer III) in seconds, or None when it can't be read."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return None
    key = (str(p), st.st_mtime_ns, st.st_size)
    if key not in _lengths:
        _lengths[key] = _read_mp3_seconds(p, st.st_size)
    return _lengths[key]


def _read_mp3_seconds(p: Path, size: int) -> float | None:
    try:
        with p.open("rb") as f:
            head = f.read(10)
            start = 0
            if head[:3] == b"ID3" and len(head) == 10:
                start = 10 + ((head[6] & 0x7F) << 21 | (head[7] & 0x7F) << 14 | (head[8] & 0x7F) << 7 | (head[9] & 0x7F))
                if head[5] & 0x10:
                    start += 10
            f.seek(start)
            b = f.read(8192)
    except OSError:
        return None
    for i in range(len(b) - 4):
        if b[i] != 0xFF or b[i + 1] & 0xE0 != 0xE0:
            continue
        ver, layer = (b[i + 1] >> 3) & 3, (b[i + 1] >> 1) & 3
        bri, sri = b[i + 2] >> 4, (b[i + 2] >> 2) & 3
        if ver == 1 or layer != 1 or bri in (0, 15) or sri == 3:
            continue
        rate = _SR[ver][sri]
        spf = 1152 if ver == 3 else 576
        mono = (b[i + 3] >> 6) == 3
        x = i + 4 + ((17 if mono else 32) if ver == 3 else (9 if mono else 17))
        if b[x:x + 4] in (b"Xing", b"Info") and int.from_bytes(b[x + 4:x + 8], "big") & 1:
            frames = int.from_bytes(b[x + 8:x + 12], "big")
            if frames:
                return frames * spf / rate
        kbps = _BR[1 if ver == 3 else 2][bri]
        return (size - start - i) * 8 / (kbps * 1000)
    return None


def clip_seconds(token: str, name: str) -> float | None:
    """Length of a recipe's clip ('step-3.mp3', 'step-3.mp3?v=17…', 'qa-2.mp3'); None if it isn't there (yet)."""
    try:
        return mp3_seconds(store.rdir(token) / "audio" / name.split("?")[0])
    except ValueError:
        return None


def _mmss(s) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def seek_bar(key: str, label: str, seconds=None) -> Markup:
    """A seek bar for one clip: a range input plus elapsed and total time. `key` ties it to its clip (the clip's
    URL, or 'qa:<id>' for an answer); static/seek.js drives it. Hidden without JavaScript (app.css), where the play
    link opens the MP3 in the phone's own player instead. seek.js builds the same markup for new answers."""
    dur = f"{seconds:.2f}" if seconds else "0"
    total = _mmss(seconds) if seconds else "–:––"
    return Markup(f'<div class="seek" data-seek="{escape(key)}" data-dur="{dur}">'
                  f'<input class="seek-in" type="range" min="0" max="{dur}" step="any" value="0" aria-label="{escape(label)}">'
                  f'<span class="seek-t" aria-hidden="true"><span data-seek-at>0:00</span><span data-seek-len>{total}</span></span>'
                  '</div>')


# ---------- assets ----------

_versions: dict[str, str] = {}


def asset(path: str) -> str:
    """'/static/app.css' -> '/static/app.css?v=<content hash>', so browsers can cache it for a year."""
    v = _versions.get(path)
    if v is None:
        try:
            v = hashlib.sha256((STATIC / path.removeprefix("/static/")).read_bytes()).hexdigest()[:10]
        except OSError:
            v = "0"
        _versions[path] = v
    return f"{path}?v={v}"


def font(name: str) -> str:
    return f"/static/fonts/{name}?v={FONT_VERSION}"


# ---------- filters ----------

def ago(ts) -> str:
    """Unix time -> '5 min ago' (English, the sender's side)."""
    try:
        s = max(0, time.time() - float(ts))
    except (TypeError, ValueError):
        return ""
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} min ago"
    if s < 86400:
        return f"{int(s // 3600)} h ago"
    if s < 86400 * 7:
        d = int(s // 86400)
        return "yesterday" if d == 1 else f"{d} days ago"
    return time.strftime("%-d %b", time.localtime(float(ts)))


def seconds_en(s) -> str:
    """159.0 -> '2 min 39 s'."""
    try:
        s = int(round(float(s)))
    except (TypeError, ValueError):
        return ""
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def minutes_en(m) -> str:
    """Step duration in minutes -> '30 s', '5 min', '8 h', '1 h 25 min'."""
    try:
        m = float(m)
    except (TypeError, ValueError):
        return ""
    if m < 1:
        return f"{round(m * 60)} s"
    if m >= 60:
        h, mm = divmod(round(m), 60)
        return f"{h} h" + (f" {mm} min" if mm else "")
    return f"{m:g} min"


def minutes_si(m) -> str:
    """Step duration in minutes -> spoken-style Sinhala: 'තත්පර 30', 'විනාඩි 5', 'පැය 8', 'පැය 1 විනාඩි 25'."""
    try:
        m = float(m)
    except (TypeError, ValueError):
        return ""
    if m < 1:
        return f"තත්පර {round(m * 60)}"
    if m >= 60:
        h, mm = divmod(round(m), 60)
        return f"පැය {h}" + (f" විනාඩි {mm}" if mm else "")
    return f"විනාඩි {m:g}"


def elapsed(started) -> str:
    """Seconds since a Unix time -> '1:42' (the progress clock before JS takes over)."""
    try:
        s = max(0, int(time.time() - float(started)))
    except (TypeError, ValueError):
        return ""
    return f"{s // 60}:{s % 60:02d}"


def usd(x) -> str:
    try:
        return f"${float(x):.3f}"
    except (TypeError, ValueError):
        return "–"


STATE_LABELS = {
    "queued": "In the queue",
    "watching": "Watching the video",
    "adapting": "Writing the Sinhala",
    "voicing": "Recording audio",
    "done": "Ready to share",
    "error": "Didn't work",
}


def video_id_for(token: str) -> str:
    """Reverse lookup for the retry button on a failed job (status.json has no video id)."""
    for vid, tok in store.index().items():
        if tok == token:
            return vid
    return ""


# ---------- the cook's page: words in two languages ----------
# Every word the cook's page shows, in Sinhala and English. The template gets the table as `t`; chef.js and ask.js
# get the same table as JSON (window.SRA.t). "{n}" and "{total}" are filled in where they appear.
STRINGS = {
    "si": {
        "lang_name": "සිං", "lang_label": "භාෂාව", "back": "ආපසු", "theme": "එළිය හෝ අඳුරු පෙනුම මාරු කරන්න",
        "to_top": "උඩටම යන්න",
        "where_home": "", "where_done": "ඉවරයි", "step_of": "පියවර {total}න් {n}",
        "time": "මුළු කාලය", "serves": "{n} දෙනෙකුට",
        "ing_h": "අමුද්‍රව්‍ය", "ing_listen": "අමුද්‍රව්‍ය අහන්න", "ing_seek": "අමුද්‍රව්‍ය: ඉස්සරහට හෝ පස්සට යන්න",
        "ing_ready": "{name} ලෑස්තියි", "or": "නැත්නම්", "tools": "අවශ්‍ය උපකරණ", "kitchen_note": "කුස්සියට ඉඟියක්",
        "start": "උයන්න පටන් ගන්න",
        "listen_step": "පියවර {n} අහන්න", "step_seek": "පියවර {n}: ඉස්සරහට හෝ පස්සට යන්න", "look_for": "බලාගන්න",
        "prev": "කලින්", "next": "ඊළඟ", "finish": "ඉවරයි",
        "done_h": "රසට කන්න!", "tips_h": "ඉඟි", "all_listen": "මුළු රෙසිපියම අහන්න",
        "all_seek": "මුළු රෙසිපිය: ඉස්සරහට හෝ පස්සට යන්න", "video": "මුල් වීඩියෝව බලන්න", "again": "මුල ඉඳන් ආයෙත්",
        "ask_ph": "ප්‍රශ්නයක් අහන්න…", "ask_label": "ප්‍රශ්නය", "mic": "කතා කරලා අහන්න", "send": "යවන්න",
        "stop": "කතා කරලා ඉවර නම් ඔබන්න", "cancel": "අවලංගු කරන්න",
        "answer": "උත්තරය", "ok": "හරි", "hear": "උත්තරය අහන්න", "answer_seek": "උත්තරය: ඉස්සරහට හෝ පස්සට යන්න",
        "w_hear": "ප්‍රශ්නය අහගන්නවා…", "w_find": "උත්තරය හොයනවා…", "w_soon": "තව ටිකයි…", "w_voice": "හඬ ලෑස්ති කරනවා…",
        "voice_err": "හඬ ආවේ නෑ. ආයෙත් ඔබන්න.",
        "err_network": "සමාවෙන්න, අන්තර්ජාලය හරියට නෑ වගේ. ආයෙත් අහන්න.",
        "err_server": "සමාවෙන්න, දැන් උත්තර දෙන්න බැරි වුණා. ආයෙත් අහන්න.",
        "err_too_short": "ප්‍රශ්නය ඇහුණේ නෑ. බොත්තම ඔබලා ටිකක් වෙලා කතා කරන්න.",
        "err_no_mic": "මයික් එක පාවිච්චි කරන්න බෑ. ප්‍රශ්නය ලියලා යවන්න.",
        "err_mic_denied": "මයික් එකට අවසර නෑ. ප්‍රශ්නය ලියලා යවන්න, නැත්නම් සැකසුම් වලින් අවසර දෙන්න.",
        "err_limit": "අද ප්‍රශ්න ගොඩක් අහලා. හෙට ආයෙත් උත්සාහ කරන්න.",
        "err_unclear": "සමාවෙන්න, ප්‍රශ්නය හරියට ඇහුණේ නෑ. ආයෙත් ටිකක් ළඟින් කියන්න.",
        "lost_title": "ලින්ක් එක වැඩ කරන්නේ නෑ", "lost_h": "මේ ලින්ක් එක වැඩ කරන්නේ නෑ",
        "lost_p": "ලින්ක් එක එවපු කෙනාගෙන් ආයෙත් ඉල්ලන්න.",
    },
    "en": {
        "lang_name": "EN", "lang_label": "Language", "back": "Back", "theme": "Switch between light and dark",
        "to_top": "Back to top",
        "where_home": "", "where_done": "Finished", "step_of": "Step {n} of {total}",
        "time": "Total time", "serves": "Serves {n}",
        "ing_h": "Ingredients", "ing_listen": "Listen to the ingredients", "ing_seek": "Ingredients: move forward or back",
        "ing_ready": "{name} is ready", "or": "Or", "tools": "You will need", "kitchen_note": "Kitchen tip",
        "start": "Start cooking",
        "listen_step": "Listen to step {n}", "step_seek": "Step {n}: move forward or back", "look_for": "Look for",
        "prev": "Back", "next": "Next", "finish": "Done",
        "done_h": "Enjoy!", "tips_h": "Tips", "all_listen": "Listen to the whole recipe",
        "all_seek": "Whole recipe: move forward or back", "video": "Watch the original video", "again": "Start again",
        "ask_ph": "Ask a question…", "ask_label": "Question", "mic": "Ask by voice", "send": "Send",
        "stop": "Tap when you have finished speaking", "cancel": "Cancel",
        "answer": "Answer", "ok": "OK", "hear": "Listen to the answer", "answer_seek": "Answer: move forward or back",
        "w_hear": "Listening to your question…", "w_find": "Finding the answer…", "w_soon": "Almost there…",
        "w_voice": "Preparing the voice…", "voice_err": "The voice didn't come. Tap again.",
        "err_network": "Sorry, the internet connection seems weak. Please ask again.",
        "err_server": "Sorry, the answer couldn't be found just now. Please ask again.",
        "err_too_short": "The question wasn't heard. Hold on a little longer while you speak.",
        "err_no_mic": "The microphone can't be used. Type your question instead.",
        "err_mic_denied": "No permission for the microphone. Type your question, or allow it in settings.",
        "err_limit": "A lot of questions were asked today. Please try again tomorrow.",
        "err_unclear": "Sorry, the question wasn't clear. Please say it again, a little closer.",
        "lost_title": "This link doesn't work", "lost_h": "This link doesn't work",
        "lost_p": "Ask the person who sent it for the link again.",
    },
}
LANGS = ("si", "en")


def cook_lang(request) -> str:
    """The cook's language: ?lang=si|en first (it works without JavaScript), then the `lang` cookie, else Sinhala."""
    q = request.query_params.get("lang")
    if q in LANGS:
        return q
    c = request.cookies.get("lang")
    return c if c in LANGS else "si"


_SINHALA = re.compile(r"[\u0D80-\u0DFF]")


def lang_attr(text, page_lang: str) -> Markup:
    """' lang="si"' on a piece of Sinhala shown on the English page (a fallback), so it gets the Sinhala font."""
    return Markup(' lang="si"') if page_lang == "en" and text and _SINHALA.search(str(text)) else Markup("")


def cook_view(recipe: dict, lang: str) -> dict:
    """What the cook's page shows, in one language. Audio is always Sinhala; in English the words come from
    english_view(), so nothing on the page is left in Sinhala: a side note with no English
    (a recipe made before the English was written) is left out, and only the name, amount and step text fall back."""
    si = recipe.get("sinhala") or {}
    t = STRINGS[lang]
    ings = [{"id": i.get("id"), "name": i.get("name_si") or "", "amount": i.get("amount_si") or "",
             "sub": i.get("substitute_si") or None} for i in si.get("ingredients") or []]
    steps = [{"n": s.get("n"), "text": s.get("text_si") or "", "cue": s.get("cue_si") or None}
             for s in si.get("steps") or []]
    view = {"title": si.get("title_si") or "", "time": si.get("time_si") or "",
            "serves": t["serves"].replace("{n}", str(si["servings"])) if si.get("servings") else "",
            "ingredients": ings, "steps": steps, "tips": list(si.get("tips_si") or []),
            "kitchen_note": si.get("kitchen_note_si") or None, "tools": list(si.get("equipment_si") or [])}
    if lang != "en":
        return view
    ev = english_view(recipe)
    en_ing = {i.get("id"): i for i in ev.get("ingredients") or []}
    for i in ings:
        e = en_ing.get(i["id"]) or {}
        i["name"] = e.get("name") or i["name"]
        i["amount"] = e.get("amount") or i["amount"]
        i["sub"] = e.get("substitute") or None  # no Sinhala left on the English page
    en_steps = {s.get("n"): s for s in ev.get("steps") or []}
    for s in steps:
        e = en_steps.get(s["n"]) or {}
        s["text"] = e.get("text") or s["text"]
        s["cue"] = (e.get("cue") or None) if s["cue"] else None
    view["title"] = ev.get("title") or view["title"]
    view["time"] = ev.get("time") or (minutes_en(ev["total_minutes"]) if ev.get("total_minutes") else view["time"])
    view["tips"] = list(ev.get("tips") or [])
    view["kitchen_note"] = ev.get("kitchen_note") or None
    view["tools"] = list(ev.get("equipment") or view["tools"])
    return view


# ---------- friendly 404s ----------

_CHEF_PAGE = re.compile(r"^/r/[^/]+/?$")


def _wants_page(request) -> bool:
    path = request.url.path
    return (request.method in ("GET", "HEAD") and "text/html" in request.headers.get("accept", "")
            and not path.startswith(("/api/", "/static/")) and not path.endswith(".mp3"))


def install(app, tpl) -> None:
    env = tpl.env
    env.filters.update(ago=ago, elapsed=elapsed, seconds_en=seconds_en, minutes_en=minutes_en, minutes_si=minutes_si,
                       usd=usd)
    env.globals.update(icon=icon, sprite=sprite, seek_bar=seek_bar, clip_seconds=clip_seconds, theme_toggle=theme_toggle, doodles=doodles, pot_art=pot_art, asset=asset, font=font,
                       video_id_for=video_id_for, english_view=english_view, step_flags=step_flags, lang_attr=lang_attr,
                       state_label=lambda s: STATE_LABELS.get(s, s or "Unknown"),
                       CHEF_ICONS=CHEF_ICONS, SENDER_ICONS=SENDER_ICONS)

    def not_found(request):
        chef = bool(_CHEF_PAGE.match(request.url.path))
        if chef:
            lang = cook_lang(request)
            return tpl.TemplateResponse(request, "404_chef.html", {"lang": lang, "t": STRINGS[lang]}, status_code=404)
        return tpl.TemplateResponse(request, "404.html", {}, status_code=404)

    async def http_error(request, exc):
        # Only page-style 404s get HTML. Redirects (need_auth's 303), API errors, audio and static files pass through.
        if exc.status_code == 404 and _wants_page(request):
            return not_found(request)
        return await http_exception_handler(request, exc)

    async def bad_token(request, exc):
        # store.rdir() rejects tokens with odd characters; for a page that is just a link that doesn't exist.
        if str(exc) == "bad token" and _wants_page(request):
            return not_found(request)
        raise exc

    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(ValueError, bad_token)
    app.add_middleware(_StaticCache)
    app.add_middleware(GZipMiddleware, minimum_size=1024)  # HTML/CSS/JS/JSON only; audio and fonts are excluded


class _StaticCache:
    """Versioned static files (?v=...) never change, so let phones keep them for a year."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/static/") or b"v=" not in scope.get("query_string", b""):
            await self.app(scope, receive, send)
            return

        async def send_cached(message):
            if message["type"] == "http.response.start" and message["status"] == 200:
                MutableHeaders(scope=message)["Cache-Control"] = "public, max-age=31536000, immutable"
            await send(message)

        await self.app(scope, receive, send_cached)
