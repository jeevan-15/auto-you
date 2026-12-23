"""1280x720 thumbnail. Three compositions and five accents rotate between videos."""
import math
import random

from PIL import Image, ImageDraw

import animator
import config

W, H = 1280, 720


def _art(img, d, style, color, rnd):
    cx, cy = (980, 360) if style != 1 else (300, 360)
    animator.glow(img, cx, cy, 460, color)
    if style == 0:  # black-hole disc
        for k in range(26):
            rx, ry = 130 + k * 9, 40 + k * 3.2
            d.arc([cx - rx, cy - ry, cx + rx, cy + ry], rnd.randint(0, 360), rnd.randint(380, 640),
                  fill=animator.rgba(color if k % 3 else config.AMBER, 1 - k / 30), width=5)
        d.ellipse([cx - 120, cy - 120, cx + 120, cy + 120], fill=(0, 0, 0, 255),
                  outline=animator.rgba(config.TEXT, 1), width=5)
    elif style == 1:  # orbiting atom with a question mark
        for k in range(3):
            points = []
            turn = k * math.pi / 3
            for a in range(0, 361, 4):
                x, y = 250 * math.cos(math.radians(a)), 90 * math.sin(math.radians(a))
                points.append((cx + x * math.cos(turn) - y * math.sin(turn),
                               cy + x * math.sin(turn) + y * math.cos(turn)))
            d.line(points, fill=animator.rgba(color, 0.95), width=8)
            x, y = points[rnd.randrange(len(points))]
            d.ellipse([x - 20, y - 20, x + 20, y + 20], fill=animator.rgba(config.TEXT, 1))
        d.ellipse([cx - 85, cy - 85, cx + 85, cy + 85], fill=animator.rgba(config.AMBER, 1))
        d.text((cx, cy), "?", font=animator.font("bold", 130), fill=config.BG_TOP, anchor="mm")
    else:  # warped spacetime grid
        def warp(x, y):
            dx, dy = x - cx, y - cy
            pull = 1 - 0.68 * math.exp(-(dx * dx + dy * dy) / 42000)
            return cx + dx * pull, cy + dy * pull
        for g in range(-360, 361, 55):
            d.line([warp(cx + g, cy + s) for s in range(-360, 361, 12)], fill=animator.rgba(color, 0.9), width=4)
            d.line([warp(cx + s, cy + g) for s in range(-360, 361, 12)], fill=animator.rgba(color, 0.9), width=4)
        d.ellipse([cx - 55, cy - 55, cx + 55, cy + 55], fill=animator.rgba(config.TEXT, 1))


def make_thumbnail(headline: str, accent_word: str, index: int, seed: int, path) -> None:
    rnd = random.Random(seed)
    style = index % 3
    color = config.PALETTE[index % 5]
    highlight = config.AMBER if color != config.AMBER else config.CYAN
    img = animator.backdrop(index % 4).resize((W, H))
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(220):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.6, 2.6)
        d.ellipse([x - r, y - r, x + r, y + r], fill=animator.rgba(config.TEXT, rnd.uniform(0.2, 0.9)))
    _art(img, d, style, color, rnd)
    words = headline.upper().split()[:5] or ["THE", "UNSOLVED"]
    accent = accent_word.upper().strip(".,!?")
    x = 60 if style != 1 else 600
    box = 620
    size = 170
    while size > 60 and max(animator.font("bold", size).getlength(w) for w in words) > box:
        size -= 6
    size = min(size, int(560 / len(words) / 1.02))
    f = animator.font("bold", size)
    y = H / 2 - size * 1.04 * (len(words) - 1) / 2
    for word in words:
        fill = highlight if word.strip(".,!?") == accent else config.TEXT
        d.text((x, y), word, font=f, fill=fill, anchor="lm", stroke_width=max(5, size // 14), stroke_fill=(0, 0, 0))
        y += size * 1.04
    d.rectangle([0, H - 14, W, H], fill=color)
    img.save(path, "PNG", optimize=True)
