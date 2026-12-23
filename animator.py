"""Procedural motion graphics: every frame is a pure function of (shot, local time)."""
import math
import random
import subprocess
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from multiprocessing import cpu_count

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

import config

W, H, FPS = config.WIDTH, config.HEIGHT, config.FPS
CX = W // 2
# content lives between the header and the caption area
TOP, BOTTOM = 130, 860


# ------------------------------------------------------------------ primitives
def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def back(x):
    x = clamp(x)
    return 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2


@lru_cache(maxsize=256)
def font(kind: str, size: int):
    paths = {"bold": config.FONT_BOLD, "regular": config.FONT_REGULAR, "mono": config.FONT_MONO}[kind]
    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    raise RuntimeError(f"No usable font among {paths}")


def rgba(color, alpha=1.0):
    return (color[0], color[1], color[2], int(255 * clamp(alpha)))


@lru_cache(maxsize=512)
def fit(text: str, kind: str, size: int, max_width: int, max_lines: int = 2):
    """Wrap text, shrinking the font until it fits. Returns (font, lines, line_height)."""
    words = text.split() or [""]
    while True:
        f = font(kind, size)
        lines, line = [], ""
        for word in words:
            trial = f"{line} {word}".strip()
            if f.getlength(trial) <= max_width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
        if (len(lines) <= max_lines and all(f.getlength(l) <= max_width for l in lines)) or size <= 18:
            return f, lines[:max_lines], int(size * 1.18)
        size -= 3


def text(d, xy, value, kind="bold", size=48, color=config.TEXT, alpha=1.0, width=1600,
         lines=2, anchor="m"):
    """Draw wrapped text centred vertically on y. anchor: l, m or r."""
    if alpha <= 0.01 or not value:
        return
    f, rows, lh = fit(value, kind, size, width, lines)
    x, y = xy
    y -= lh * (len(rows) - 1) / 2
    for i, row in enumerate(rows):
        d.text((x, y + i * lh), row, font=f, fill=rgba(color, alpha), anchor=anchor + "m")


@lru_cache(maxsize=64)
def glow_sprite(radius: int, color: tuple) -> Image.Image:
    yy, xx = np.mgrid[-radius:radius, -radius:radius].astype(np.float32)
    a = np.clip(1 - np.sqrt(xx * xx + yy * yy) / radius, 0, 1) ** 2
    img = np.zeros((radius * 2, radius * 2, 4), np.uint8)
    img[..., :3] = color
    img[..., 3] = (a * 150).astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def glow(img, x, y, radius, color):
    sprite = glow_sprite(radius, color)
    img.paste(sprite, (int(x - radius), int(y - radius)), sprite)


def card(d, box, color, alpha, width=3):
    d.rounded_rectangle(box, radius=22, fill=(18, 22, 48, int(215 * alpha)),
                        outline=rgba(color, alpha), width=width)


@lru_cache(maxsize=8)
def backdrop(variant: int) -> Image.Image:
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    top, bottom = np.array(config.BG_TOP, np.float32), np.array(config.BG_BOTTOM, np.float32)
    arr = np.repeat(top * (1 - y) + bottom * y, W, axis=1)
    img = Image.fromarray(arr.astype(np.uint8), "RGB")
    spots = [(350, 250), (1600, 300), (1500, 850), (400, 800)]
    glow(img, *spots[variant % 4], 620, config.PALETTE[variant % 5])
    glow(img, *spots[(variant + 2) % 4], 520, config.VIOLET)
    return Image.blend(Image.fromarray(arr.astype(np.uint8), "RGB"), img, 0.35)


def ambient(img, d, t, seed):
    drift = (t * 14) % 96
    for x in range(-96, W + 96, 96):
        d.line([(x + drift * 0.5, 0), (x + drift * 0.5, H)], fill=rgba(config.GRID, 0.13), width=1)
    for y in range(-96, H + 96, 96):
        d.line([(0, y + drift), (W, y + drift)], fill=rgba(config.GRID, 0.13), width=1)
    rnd = random.Random(seed)
    for _ in range(90):
        depth = rnd.uniform(0.2, 1.0)
        x = (rnd.uniform(0, W) + t * 26 * depth) % W
        y = (rnd.uniform(0, H) - t * 11 * depth) % H
        r = 1 + 2.4 * depth
        twinkle = 0.55 + 0.45 * math.sin(t * 2 * depth + rnd.uniform(0, 6))
        d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(config.TEXT, 0.5 * depth * twinkle))


# ------------------------------------------------------------------ layouts
# signature: (img, draw, shot, t, duration, accent)
def _items(shot, lo, hi):
    items = [i for i in shot.get("items", []) if i.get("label")][:hi]
    fillers = [shot.get("kicker") or "The clue", shot.get("headline") or "The question",
               shot.get("stat_label") or "The answer"]
    while len(items) < lo:
        items.append({"label": fillers[len(items) % 3], "value": len(items) + 1, "detail": ""})
    return items


def heading(d, shot, t, accent):
    a = ease(t / 0.6)
    text(d, (CX, TOP + 45 - 30 * (1 - a)), shot["headline"], size=68, alpha=a, width=1650)
    half = 130 * ease((t - 0.2) / 0.8)
    d.rounded_rectangle([CX - half, TOP + 125, CX + half, TOP + 132], radius=3, fill=rgba(accent, a))


def layout_title(img, d, shot, t, dur, accent):
    glow(img, CX, 480, 420, accent)
    for k in range(3):
        r = 250 + k * 110 + 14 * math.sin(t * 1.4 + k)
        start = (t * (22 - k * 6) * (1 if k % 2 == 0 else -1)) % 360
        d.arc([CX - r, 480 - r * 0.62, CX + r, 480 + r * 0.62], start, start + 210,
              fill=rgba(accent, 0.45 - k * 0.1), width=4)
    text(d, (CX, 300), shot.get("kicker", "").upper(), "mono", 36, accent, ease(t / 0.5))
    f, rows, _ = fit(shot["headline"].upper(), "bold", 124, 1550, 3)
    lh, index = int(f.size * 1.16), 0
    y = 490 - lh * (len(rows) - 1) / 2
    for row in rows:
        x = CX - f.getlength(row) / 2
        for word in row.split():
            p = clamp((t - 0.15 - index * 0.14) / 0.45)
            if p > 0:
                d.text((x, y + 60 * (1 - back(p))), word, font=f, fill=rgba(config.TEXT, ease(p)), anchor="lm")
            x += f.getlength(word + " ")
            index += 1
        y += lh


def layout_stat(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    cy = 565
    glow(img, CX, cy, 380, accent)
    p = ease((t - 0.3) / min(2.5, dur * 0.5))
    d.arc([CX - 240, cy - 240, CX + 240, cy + 240], 0, 360, fill=rgba(config.GRID, 0.7), width=14)
    d.arc([CX - 240, cy - 240, CX + 240, cy + 240], -90, -90 + 360 * p, fill=rgba(accent, 1), width=18)
    for k in range(60):
        angle = k / 60 * math.tau + t * 0.25
        r1, r2 = 262, 270 + 10 * (k % 5 == 0)
        d.line([(CX + r1 * math.cos(angle), cy + r1 * math.sin(angle)),
                (CX + r2 * math.cos(angle), cy + r2 * math.sin(angle))], fill=rgba(accent, 0.4), width=3)
    value = shot.get("stat_value") or shot.get("kicker") or "?"
    number = value.replace(",", "")
    try:
        head = number.rstrip("%+xKMB ")
        if "e" in head.lower():
            raise ValueError("keep scientific notation exactly as written")
        target = float(head)
        decimals = len(head.split(".")[1]) if "." in head else 0
        shown = f"{target * p:,.{decimals}f}" if "," in value or target < 1000 or target > 2100 else value
        if shown != value:
            shown += number[len(head):]
    except ValueError:
        shown = value
    text(d, (CX, cy), shown, size=136, color=config.TEXT, alpha=ease((t - 0.3) / 0.4), width=420, lines=2)
    text(d, (CX, 850), shot.get("stat_label", ""), "regular", 42, config.MUTED, ease((t - 0.9) / 0.6), 1500, 1)


def layout_bars(img, d, shot, t, dur, accent):
    items = [i for i in shot.get("items", []) if i.get("label") and i.get("value")][:5]
    if len(items) < 2:  # no real numbers: show the idea without inventing any
        layout_evidence(img, d, shot, t, dur, accent)
        return
    heading(d, shot, t, accent)
    peak = max(abs(i.get("value") or 0) for i in items) or 1
    row = min(150, 540 // len(items))
    y0 = 340 + (540 - row * len(items)) // 2
    for k, item in enumerate(items):
        y = y0 + k * row
        p = ease((t - 0.4 - k * 0.35) / 1.4)
        color = config.PALETTE[k % 5]
        value = abs(item.get("value") or 0)
        width = max(14, 900 * value / peak) * p
        text(d, (500, y + row / 2), item["label"], size=40, alpha=ease((t - k * 0.2) / 0.5), width=380, anchor="r")
        d.rounded_rectangle([540, y + 26, 540 + 900, y + row - 26], radius=16, fill=rgba(config.GRID, 0.22))
        if width > 2:
            d.rounded_rectangle([540, y + 26, 540 + width, y + row - 26], radius=16, fill=rgba(color, 0.9))
            sheen = 540 + (t * 420 + k * 130) % max(width, 1)
            d.line([(sheen, y + 30), (sheen, y + row - 30)], fill=rgba(config.TEXT, 0.55), width=5)
        real = item["value"]
        if p >= 1:
            shown = f"{real:,.0f}" if abs(real) >= 100 else f"{real:.3g}"
        else:
            shown = f"{real * p:,.0f}" if abs(real) >= 100 else f"{real * p:.2g}"
        text(d, (1470, y + row / 2), f"{shown} {item.get('detail', '')}".strip(), "mono", 32, color,
             ease((t - 0.6 - k * 0.35) / 0.4), 380, 2, "l")


def layout_flow(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    items = _items(shot, 3, 5)
    n = len(items)
    gap = 1700 / n
    pts = [(110 + gap * (k + 0.5), 540 + (95 if k % 2 else -55)) for k in range(n)]
    step = min(0.9, dur * 0.55 / n)
    for k in range(n - 1):
        p = ease((t - 0.5 - k * step) / 0.7)
        (x1, y1), (x2, y2) = pts[k], pts[k + 1]
        d.line([(x1, y1), (x1 + (x2 - x1) * p, y1 + (y2 - y1) * p)], fill=rgba(accent, 0.75), width=6)
        if p >= 1:
            for j in range(3):
                q = (t * 0.55 + j / 3) % 1
                x, y = x1 + (x2 - x1) * q, y1 + (y2 - y1) * q
                d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=rgba(config.TEXT, 0.9))
    for k, (item, (x, y)) in enumerate(zip(items, pts)):
        p = clamp((t - 0.3 - k * step) / 0.5)
        if p <= 0:
            continue
        r = max(1.0, 92 * back(p) + 4 * math.sin(t * 2.2 + k))
        color = config.PALETTE[k % 5]
        glow(img, x, y, 150, color)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(18, 22, 48, 245), outline=rgba(color, 1), width=6)
        text(d, (x, y), str(k + 1), "mono", 60, color, p)
        text(d, (x, y + 150), item["label"], size=38, alpha=p, width=int(gap) - 20)
        text(d, (x, y + 215), item.get("detail", ""), "regular", 28, config.MUTED, p, int(gap) - 20)


def layout_timeline(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    items = _items(shot, 3, 6)
    n = len(items)
    y, x0, x1 = 560, 130, 1790
    progress = ease((t - 0.3) / max(2.0, dur * 0.65))
    d.line([(x0, y), (x1, y)], fill=rgba(config.GRID, 0.8), width=8)
    head = x0 + (x1 - x0) * progress
    d.line([(x0, y), (head, y)], fill=rgba(accent, 1), width=10)
    glow(img, head, y, 90, accent)
    slot = (x1 - x0) / n
    for k, item in enumerate(items):
        x = x0 + slot * (k + 0.5)
        p = clamp((head - x + 40) / 120)
        r = max(1.0, 14 + 12 * back(p))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(14, 17, 38, 255),
                  outline=rgba(accent if p > 0 else config.GRID, 1), width=6)
        if p <= 0:
            continue
        up = k % 2 == 0
        cy = y - 135 if up else y + 165
        d.line([(x, y + (-30 if up else 30)), (x, cy + (75 if up else -85))], fill=rgba(accent, p * 0.6), width=3)
        width = int(min(330, slot * 1.55))
        card(d, [x - width / 2, cy - 85, x + width / 2, cy + 75], accent, p)
        text(d, (x, cy - 35), item["label"], size=38, color=accent, alpha=p, width=width - 24, lines=1)
        text(d, (x, cy + 25), item.get("detail", ""), "regular", 28, alpha=p, width=width - 24, lines=2)


def layout_versus(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    items = _items(shot, 2, 2)
    p = ease((t - 0.25) / 0.8)
    for k, item in enumerate(items):
        color = config.CYAN if k == 0 else config.CORAL
        offset = (-1 if k == 0 else 1) * (1 - p) * 700
        bob = 8 * math.sin(t * 1.3 + k * 3)
        x0 = (130 if k == 0 else 1040) + offset
        card(d, [x0, 340 + bob, x0 + 750, 830 + bob], color, p, 5)
        cx = x0 + 375
        glow(img, cx, 470 + bob, 150, color)
        for j in range(3):
            r = 45 + j * 26
            start = t * (60 + j * 25) * (1 if k == 0 else -1) % 360
            d.arc([cx - r, 470 + bob - r, cx + r, 470 + bob + r], start, start + 240, fill=rgba(color, p), width=6)
        text(d, (cx, 645 + bob), item["label"], size=60, alpha=p, width=680)
        text(d, (cx, 750 + bob), item.get("detail", ""), "regular", 36, config.MUTED, ease((t - 1) / 0.6), 660)
    q = back((t - 0.8) / 0.6) if t > 0.8 else 0
    if q > 0:
        r = max(1.0, 68 * q + 5 * math.sin(t * 4))
        d.ellipse([CX - r, 585 - r, CX + r, 585 + r], fill=rgba(config.AMBER, 1))
        text(d, (CX, 585), "VS", size=52, color=config.BG_TOP)


def layout_quote(img, d, shot, t, dur, accent):
    quote = shot.get("quote") or shot["headline"]
    glow(img, CX, 500, 500, accent)
    text(d, (200, 250), "\u201c", size=280, color=accent, alpha=ease(t / 0.6))
    f, rows, _ = fit(quote, "bold", 82, 1500, 4)
    lh = int(f.size * 1.3)
    y = 500 - lh * (len(rows) - 1) / 2
    total = max(1, len(quote.split()))
    lit, index = (t - 0.2) / max(1.0, dur * 0.65) * total, 0
    for row in rows:
        x = CX - f.getlength(row) / 2
        for word in row.split():
            p = clamp(lit - index)
            color = accent if 0 <= lit - index < 1.6 else config.TEXT
            d.text((x, y - 8 * p), word, font=f, fill=rgba(color, 0.18 + 0.82 * p), anchor="lm")
            x += f.getlength(word + " ")
            index += 1
        y += lh
    half = 420 * ease(t / max(1.0, dur * 0.8))
    d.line([(CX - half, 815), (CX + half, 815)], fill=rgba(accent, 0.9), width=5)
    text(d, (CX, 855), shot.get("kicker", "").upper(), "mono", 30, config.MUTED, ease((t - 1) / 0.6))


def layout_orbit(img, d, shot, t, dur, accent):
    items = _items(shot, 3, 6)
    cy = 500
    text(d, (CX, TOP + 25), shot.get("kicker", "").upper(), "mono", 34, accent, ease(t / 0.5))
    glow(img, CX, cy, 330, accent)
    n = len(items)
    for k, item in enumerate(items):
        p = ease((t - 0.4 - k * 0.3) / 0.8)
        if p <= 0:
            continue
        rx, ry = 640 * p, 285 * p
        d.ellipse([CX - rx, cy - ry, CX + rx, cy + ry], outline=rgba(config.GRID, 0.3), width=2)
        angle = k / n * math.tau + t * 0.13 - 0.6
        x, y = CX + rx * math.cos(angle), cy + ry * math.sin(angle)
        color = config.PALETTE[k % 5]
        for j in range(1, 9):
            a2 = angle - j * 0.035
            tx, ty, r = CX + rx * math.cos(a2), cy + ry * math.sin(a2), 12 - j
            d.ellipse([tx - r, ty - r, tx + r, ty + r], fill=rgba(color, (1 - j / 9) * 0.6))
        card(d, [x - 165, y - 48, x + 165, y + 48], color, p)
        text(d, (x, y), item["label"], size=34, alpha=p, width=300)
    r = max(1.0, 165 * back(t / 0.7) + 6 * math.sin(t * 2))
    d.ellipse([CX - r, cy - r, CX + r, cy + r], fill=(14, 17, 40, 250), outline=rgba(accent, 1), width=7)
    text(d, (CX, cy), shot["headline"], size=44, width=270, lines=3, alpha=ease(t / 0.6))


def layout_wave(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    items = _items(shot, 2, 3)
    n = len(items)
    rows = [430 + k * (330 // max(1, n - 1)) for k in range(n)]
    reveal = ease((t - 0.3) / 1.6)
    for k, (item, y0) in enumerate(zip(items, rows)):
        color = config.PALETTE[(k * 2) % 5]
        freq, speed, amp = 0.011 + 0.006 * k, 3.2 + k, 62
        points = []
        for x in range(520, int(520 + 1320 * reveal) + 1, 8):
            envelope = 0.55 + 0.45 * math.sin(x * 0.0035 - t * 0.9 + k)
            points.append((x, y0 + amp * envelope * math.sin(x * freq - t * speed)))
        if len(points) > 1:
            d.line(points, fill=rgba(color, 0.22), width=18, joint="curve")
            d.line(points, fill=rgba(color, 1), width=5, joint="curve")
            x, y = points[-1]
            glow(img, x, y, 70, color)
        text(d, (460, y0 - 18), item["label"], size=40, color=color, alpha=ease((t - k * 0.3) / 0.5),
             width=380, anchor="r")
        text(d, (460, y0 + 36), item.get("detail", ""), "regular", 26, config.MUTED,
             ease((t - 0.4 - k * 0.3) / 0.5), 380, 2, "r")


def layout_evidence(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    items = _items(shot, 3, 4)
    n = len(items)
    width = min(500, 1700 // n - 34)
    x0 = CX - (n * width + (n - 1) * 34) / 2
    step = min(1.6, dur * 0.6 / n)
    for k, item in enumerate(items):
        p = clamp((t - 0.35 - k * step) / 0.6)
        if p <= 0:
            continue
        x = x0 + k * (width + 34)
        y = 350 + 170 * (1 - back(p)) + 7 * math.sin(t * 1.5 + k * 1.7)
        color = config.PALETTE[k % 5]
        card(d, [x, y, x + width, y + 460], color, ease(p), 4)
        d.rounded_rectangle([x + 24, y + 24, x + 200, y + 76], radius=10, fill=rgba(color, ease(p)))
        text(d, (x + 112, y + 50), f"CLUE {k + 1:02d}", "mono", 26, config.BG_TOP, p)
        text(d, (x + width / 2, y + 190), item["label"], size=48, alpha=p, width=width - 48, lines=3)
        text(d, (x + width / 2, y + 340), item.get("detail", ""), "regular", 31, config.MUTED, p, width - 48, 3)
        scan = y + 90 + ((t * 130 + k * 90) % 340)
        d.line([(x + 14, scan), (x + width - 14, scan)], fill=rgba(color, 0.3 * p), width=3)


def layout_scale(img, d, shot, t, dur, accent):
    heading(d, shot, t, accent)
    items = _items(shot, 3, 6)
    n = len(items)
    cx, base = 560, 850
    step = min(1.3, dur * 0.65 / n)
    radii = [55 + (255 - 55) * k / max(1, n - 1) for k in range(n)]
    for k in range(n - 1, -1, -1):
        p = clamp((t - 0.3 - k * step) / 0.7)
        if p <= 0:
            continue
        r = max(1.0, radii[k] * back(p))
        color = config.PALETTE[k % 5]
        d.ellipse([cx - r, base - 2 * r, cx + r, base], fill=rgba(color, 0.13), outline=rgba(color, 1), width=5)
    for k, item in enumerate(items):
        p = ease((t - 0.45 - k * step) / 0.6)
        if p <= 0:
            continue
        color = config.PALETTE[k % 5]
        y = 820 - k * (480 / max(1, n - 1))
        top = base - 2 * radii[k] + 8
        d.line([(cx, top), (960, y), (1020, y)], fill=rgba(color, p * 0.7), width=3)
        text(d, (1045 + 40 * (1 - p), y - 16), item["label"], size=40, color=color, alpha=p,
             width=800, lines=1, anchor="l")
        text(d, (1045 + 40 * (1 - p), y + 26), item.get("detail", ""), "regular", 27, config.MUTED, p,
             800, 1, "l")
    for j in range(3):
        q = (t * 0.3 + j / 3) % 1
        r = 40 + 240 * q
        d.ellipse([cx - r, base - 2 * r, cx + r, base], outline=rgba(config.TEXT, 0.25 * (1 - q)), width=2)


LAYOUTS = {"title": layout_title, "stat": layout_stat, "bars": layout_bars, "flow": layout_flow,
           "timeline": layout_timeline, "versus": layout_versus, "quote": layout_quote,
           "orbit": layout_orbit, "wave": layout_wave, "evidence": layout_evidence, "scale": layout_scale}


# ------------------------------------------------------------------ frame composition
def scene_frame(shot: dict, local: float) -> Image.Image:
    img = backdrop(shot["variant"]).copy()
    d = ImageDraw.Draw(img, "RGBA")
    ambient(img, d, shot["start"] + local, shot["variant"] + 11)
    LAYOUTS[shot["layout"]](img, d, shot, local, shot["duration"], config.PALETTE[shot["accent"]])
    # slow camera push-in: crop a slightly smaller window as the shot progresses
    zoom = 0.022 * clamp(local / max(shot["duration"], 0.1))
    if shot["index"] % 2:
        zoom = 0.022 - zoom
    mx, my = W * zoom / 2, H * zoom / 2
    return img.transform((W, H), Image.Transform.EXTENT, (mx, my, W - mx, H - my), Image.Resampling.BILINEAR)


def hud(img: Image.Image, now: float, total: float, chapters: list) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    d.text((60, 52), config.CHANNEL_NAME, font=font("mono", 26), fill=rgba(config.CYAN, 0.9), anchor="lm")
    current = 0
    for i, (start, _) in enumerate(chapters):
        if now >= start:
            current = i
    d.text((W - 60, 52), f"{current + 1:02d} / {len(chapters):02d}  {chapters[current][1].upper()[:40]}",
           font=font("mono", 26), fill=rgba(config.MUTED, 0.95), anchor="rm")
    x0, x1, y = 60, W - 60, H - 26
    d.rounded_rectangle([x0, y - 3, x1, y + 3], radius=3, fill=rgba(config.GRID, 0.6))
    d.rounded_rectangle([x0, y - 3, x0 + (x1 - x0) * clamp(now / total), y + 3], radius=3,
                        fill=rgba(config.CYAN, 1))
    for start, _ in chapters[1:]:
        x = x0 + (x1 - x0) * start / total
        d.line([(x, y - 9), (x, y + 9)], fill=rgba(config.TEXT, 0.8), width=3)


def transition(old: Image.Image, new: Image.Image, p: float, style: int) -> Image.Image:
    p = ease(p)
    if style == 0:
        return Image.blend(old, new, p)
    if style == 1:  # push left
        out = Image.new("RGB", (W, H))
        out.paste(old, (-int(W * p), 0))
        out.paste(new, (W - int(W * p), 0))
        return out
    if style == 2:  # circular reveal
        mask = Image.new("L", (W, H), 0)
        r = int(p * 1110)
        ImageDraw.Draw(mask).ellipse([CX - r, H // 2 - r, CX + r, H // 2 + r], fill=255)
        return Image.composite(new, old, mask)
    out = ImageChops.screen(old, new) if p < 0.5 else new  # light flash
    return Image.blend(old, out, p * 2) if p < 0.5 else Image.blend(ImageChops.screen(old, new), new, p * 2 - 1)


# ------------------------------------------------------------------ rendering
def render_segment(job: dict) -> str:
    shot, previous = job["shot"], job["previous"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           # shift timestamps so the caption file lines up with this segment, then shift back
           "-vf", f"setpts=PTS+{shot['frame_start'] / FPS:.6f}/TB,ass=subs.ass,setpts=PTS-STARTPTS",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-threads", "2", "-video_track_timescale", "12288", job["name"]]
    # cwd + relative names means no filtergraph path escaping is ever needed
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=job["workdir"])
    old = scene_frame(previous, previous["duration"]) if previous else None
    try:
        for f in range(shot["frames"]):
            local = f / FPS
            frame = scene_frame(shot, local)
            if old is not None and f < config.TRANSITION_FRAMES:
                frame = transition(old, frame, (f + 1) / config.TRANSITION_FRAMES, shot["index"] % 4)
            hud(frame, shot["start"] + local, job["total"], job["chapters"])
            process.stdin.write(frame.tobytes())
    except BrokenPipeError:
        pass
    process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError(f"ffmpeg failed while rendering {job['name']}")
    return job["name"]


def render_video(shots: list, chapters: list, total: float, workdir) -> str:
    jobs = [{"shot": s, "previous": shots[i - 1] if i else None, "name": f"seg_{i:03d}.mp4",
             "workdir": str(workdir), "chapters": chapters, "total": total}
            for i, s in enumerate(shots)]
    workers = max(1, cpu_count())
    print(f"Rendering {len(shots)} shots, {sum(s['frames'] for s in shots)} frames on {workers} workers")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for n, _ in enumerate(pool.map(render_segment, jobs), 1):
            if n % 10 == 0 or n == len(jobs):
                print(f"  rendered {n}/{len(jobs)}", flush=True)
    (workdir / "list.txt").write_text("".join(f"file '{j['name']}'\n" for j in jobs))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
                    "-c", "copy", "video.mp4"], cwd=workdir, check=True)
    return str(workdir / "video.mp4")
