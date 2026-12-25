"""Generate a deterministic, offline gallery for first-run exploration.

These are original procedural compositions made from gradients, shapes and
grain. They let the editor be evaluated without touching a user's library.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


PALETTES = {
    "arctic": ["#071a32", "#16466c", "#58a7c4", "#d6eef1"],
    "cobalt": ["#0a1938", "#174a83", "#4d91c3", "#f1d3a7"],
    "mist": ["#122532", "#3e6670", "#8db9af", "#e9d6ba"],
    "jade": ["#071e29", "#17636b", "#62bcaa", "#f4d58a"],
    "lagoon": ["#061c2f", "#086a83", "#23b6bd", "#ffe0a4"],
    "violet": ["#110a2c", "#412e78", "#9872ba", "#ffc37e"],
    "rose": ["#24122c", "#7a345c", "#e47776", "#ffd39c"],
    "ember": ["#1f1020", "#70283e", "#e45e3e", "#ffd084"],
    "amber": ["#2a1510", "#8a3b20", "#e08b32", "#ffe1a0"],
    "desert": ["#361b1d", "#a14f3a", "#e1a05f", "#f7d9ad"],
    "gold": ["#28190e", "#8a5423", "#dfaa4c", "#fff2bc"],
    "electric": ["#090b25", "#2c2e88", "#e04a92", "#4fe5dd"],
}


def _hex(value: str) -> np.ndarray:
    value = value.lstrip("#")
    return np.array([int(value[i : i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def _rgb_hex(value: str):
    return tuple(int(c) for c in _hex(value))


def _gradient(width: int, height: int, colors: list[str], top_bias=0.25) -> np.ndarray:
    stops = [_hex(c) for c in colors]
    pos = np.linspace(0, 1, len(stops))
    t = np.linspace(0, 1, height)
    rgb = np.stack([np.interp(t, pos, [c[ch] for c in stops]) for ch in range(3)], axis=1)
    canvas = np.broadcast_to(rgb[:, None, :], (height, width, 3)).copy()
    xx = np.linspace(-1, 1, width, dtype=np.float32)[None, :]
    yy = np.linspace(-1, 1, height, dtype=np.float32)[:, None]
    canvas += (np.exp(-((xx + 0.42) ** 2 + (yy + 0.54) ** 2) / 0.42) * 12 * (1 - top_bias))[..., None]
    return np.clip(canvas, 0, 255).astype(np.uint8)


def _atmosphere(arr: np.ndarray, rng: random.Random, strength=1.0) -> Image.Image:
    h, w = arr.shape[:2]
    noise = np.zeros((h, w), np.float32)
    for scale, weight in ((14, 0.52), (6, 0.3), (3, 0.18)):
        small = np.random.default_rng(rng.randrange(2**31)).random((max(2, scale), max(2, scale)), dtype=np.float32)
        noise += cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC) * weight
    arr = np.clip(arr.astype(np.float32) + (noise[..., None] - 0.45) * 38 * strength, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _glow_layer(size, items, blur):
    layer = Image.new("RGB", size, (0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for (cx, cy, r, color, alpha) in items:
        col = tuple(int(c * alpha) for c in _hex(color))
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    return layer.filter(ImageFilter.GaussianBlur(max(0.1, blur)))


def _add_light(base: Image.Image, layer: Image.Image) -> Image.Image:
    a = np.asarray(base, dtype=np.uint16)
    b = np.asarray(layer, dtype=np.uint16)
    return Image.fromarray(np.clip(a + b, 0, 255).astype(np.uint8), "RGB")


def _finish(im: Image.Image, rng: random.Random, out_path: Path) -> None:
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    grain = np.random.default_rng(rng.randrange(2**31)).normal(0, 2.4, (h, w, 1)).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    vignette = 1 - 0.17 * (((xx / w - 0.5) * 1.5) ** 2 + ((yy / h - 0.5) * 1.35) ** 2)
    arr = np.clip((arr + grain) * vignette[..., None], 0, 255).astype(np.uint8)
    Image.fromarray(arr, "RGB").save(out_path, "JPEG", quality=91, optimize=True, progressive=True, subsampling=1)


def _mountains(w: int, h: int, colors: list[str], rng: random.Random, cool: bool) -> Image.Image:
    base = _atmosphere(_gradient(w, h, colors[:3], 0.5), rng, 0.85)
    warm = colors[3]
    sun_x, sun_y = int(w * rng.uniform(0.23, 0.78)), int(h * rng.uniform(0.2, 0.42))
    light = _glow_layer(
        (w, h),
        [(sun_x, sun_y, int(h * 0.06), "#fff8e7", 0.9), (sun_x, sun_y, int(h * 0.26), warm, 0.38)],
        h * 0.05,
    )
    base = _add_light(base, light)
    draw = ImageDraw.Draw(base, "RGBA")
    draw.ellipse((sun_x - h * 0.035, sun_y - h * 0.035, sun_x + h * 0.035, sun_y + h * 0.035), fill=(255, 247, 224, 235))
    horizon = h * rng.uniform(0.53, 0.64)
    for i in range(5):
        depth = i / 4
        col = _hex(colors[1]).astype(float) * (1 - depth) + _hex(colors[0]).astype(float) * depth
        col = col * (0.72 - 0.25 * depth) + np.array([35, 44, 55]) * (0.28 + 0.25 * depth)
        amp = h * (0.11 - 0.012 * i)
        freq = rng.uniform(1.1, 2.6) + i * 0.25
        phase = rng.uniform(0, 6.28)
        baseline = horizon + i * h * 0.075
        pts = [(0, h)]
        for x in range(0, w + 8, 5):
            y = baseline - abs(math.sin(x / w * math.pi * freq + phase)) * amp - math.sin(x / w * 10 + phase) * amp * 0.16
            pts.append((x, int(y)))
        pts.append((w, h))
        draw.polygon(pts, fill=tuple(int(c) for c in np.clip(col, 0, 255)))
        if i < 3:
            haze = _glow_layer((w, h), [(w // 2, int(baseline), int(w * 0.65), colors[2], 0.08)], h * 0.07)
            base = _add_light(base, haze)
            draw = ImageDraw.Draw(base, "RGBA")
    if rng.random() < 0.48:
        y0 = int(h * 0.76)
        reflection = base.crop((0, y0 - int(h * 0.25), w, y0)).transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize((w, h - y0)).filter(ImageFilter.GaussianBlur(4))
        tint = Image.new("RGB", reflection.size, tuple(int(c) for c in _hex(colors[1]) * 0.75))
        base.paste(Image.blend(reflection, tint, 0.35), (0, y0))
        d = ImageDraw.Draw(base, "RGBA")
        for _ in range(25):
            yy = rng.randrange(y0, h)
            x0 = rng.randrange(0, w)
            d.line((x0, yy, x0 + rng.randrange(w // 12, w // 2), yy), fill=(220, 237, 240, rng.randrange(8, 25)), width=1)
    return base


def _ocean(w: int, h: int, colors: list[str], rng: random.Random, cool: bool) -> Image.Image:
    horizon = int(h * rng.uniform(0.4, 0.55))
    top = _gradient(w, horizon, colors[:3], 0.6)
    bottom = _gradient(w, h - horizon, [colors[1], colors[0], colors[2]], 0.2)
    base = Image.fromarray(np.vstack([top, bottom]), "RGB")
    sun_x, sun_y = int(w * rng.uniform(0.25, 0.78)), int(horizon * rng.uniform(0.68, 0.9))
    warm = colors[3]
    base = _add_light(base, _glow_layer((w, h), [(sun_x, sun_y, int(h * 0.32), warm, 0.28)], h * 0.08))
    d = ImageDraw.Draw(base, "RGBA")
    radius = h * rng.uniform(0.035, 0.07)
    d.ellipse((sun_x - radius, sun_y - radius, sun_x + radius, sun_y + radius), fill=(*_rgb_hex(warm), 240))
    for i in range(rng.randrange(24, 48)):
        yy = horizon + (h - horizon) * (i / 42) ** 1.15
        spread = h * (0.04 + (yy - horizon) / (h - horizon) * 0.36)
        length = rng.uniform(spread * 0.3, spread)
        x = sun_x + rng.gauss(0, spread * 0.38)
        alpha = int(150 * (1 - (yy - horizon) / (h - horizon) * 0.55))
        d.line((x - length, yy, x + length, yy), fill=(*_rgb_hex(warm), alpha), width=max(1, int(h * 0.005)))
    if rng.random() < 0.58:
        rw = h * rng.uniform(0.2, 0.42)
        rx = sun_x - rw * 0.5
        ry = horizon - rw * 0.32
        d.polygon([(rx, ry), (rx + rw * 0.8, ry), (rx + rw, horizon + 2), (rx - rw * 0.05, horizon + 2)], fill=(15, 25, 34, 205))
        d.line((rx + rw * 0.4, ry, rx + rw * 0.4, horizon), fill=(30, 45, 55, 200), width=max(1, int(rw * 0.025)))
    return base.filter(ImageFilter.GaussianBlur(0.35))


def _dunes(w: int, h: int, colors: list[str], rng: random.Random, cool: bool) -> Image.Image:
    base = _atmosphere(_gradient(w, h, colors[:3], 0.3), rng, 0.5)
    base = _add_light(base, _glow_layer((w, h), [(w * 0.72, h * 0.24, h * 0.3, colors[3], 0.3)], h * 0.08))
    d = ImageDraw.Draw(base, "RGBA")
    for i in range(6):
        t = i / 5
        col = _hex(colors[1]) * (1 - t) + _hex(colors[3]) * t
        col *= 0.5 + 0.4 * t
        baseline = h * (0.4 + i * 0.105)
        amp = h * rng.uniform(0.045, 0.105)
        phase = rng.uniform(0, 6)
        pts = [(0, h)]
        for x in range(0, w + 5, 4):
            y = baseline + math.sin(x / w * (2.4 + i * 0.3) + phase) * amp - math.sin(x / w * 5.5 + i) * amp * 0.17
            pts.append((x, y))
        pts.append((w, h))
        d.polygon(pts, fill=tuple(int(c) for c in np.clip(col, 0, 255)))
        for x in range(0, w - 3, 8):
            y1 = baseline + math.sin(x / w * (2.4 + i * 0.3) + phase) * amp - math.sin(x / w * 5.5 + i) * amp * 0.17
            x2 = x + 4
            y2 = baseline + math.sin(x2 / w * (2.4 + i * 0.3) + phase) * amp - math.sin(x2 / w * 5.5 + i) * amp * 0.17
            d.line((x, y1, x2, y2), fill=(255, 226, 176, 35), width=max(1, i))
    return base


def _city(w: int, h: int, colors: list[str], rng: random.Random, cool: bool) -> Image.Image:
    base = _atmosphere(_gradient(w, h, [colors[0], colors[1], colors[2]], 0.55), rng, 0.36)
    horizon = int(h * 0.74)
    base = _add_light(base, _glow_layer((w, h), [(w * rng.uniform(.25, .75), horizon, int(h * .38), colors[2], .28)], h * .1))
    d = ImageDraw.Draw(base, "RGBA")
    x = -rng.randrange(4, 28)
    ink = tuple(int(c * 0.28) for c in _hex(colors[0]))
    while x < w:
        bw = rng.randrange(max(12, w // 30), max(24, w // 12))
        bh = rng.randrange(int(h * 0.15), int(h * 0.57))
        top = horizon - bh
        d.rectangle((x, top, x + bw, h), fill=(*ink, 245))
        if rng.random() < 0.32:
            d.line((x + bw // 2, top, x + bw // 2, top - rng.randrange(8, 30)), fill=(19, 25, 37, 255), width=2)
        for wy in range(top + 7, h - 5, max(7, int(h * 0.024))):
            for wx in range(x + 4, x + bw - 3, max(6, int(w * 0.011))):
                if rng.random() < (0.25 if cool else 0.42):
                    c = colors[2] if rng.random() < .55 else colors[3]
                    d.rectangle((wx, wy, wx + max(2, bw // 18), wy + max(2, bh // 80)), fill=(*_rgb_hex(c), rng.randrange(100, 230)))
        x += bw + rng.randrange(1, 7)
    street = Image.new("RGB", (w, h), (0, 0, 0))
    sd = ImageDraw.Draw(street)
    for i in range(7):
        y = rng.randrange(horizon + 5, h - 4)
        x0 = rng.randrange(0, w)
        length = rng.randrange(w // 6, w)
        col = "#ffb657" if i % 3 == 0 else ("#ff6558" if i % 3 == 1 else "#e6f3ff")
        sd.line((x0, y, x0 + length, y), fill=tuple(int(v * .55) for v in _hex(col)), width=max(2, h // 170))
    base = _add_light(base, street.filter(ImageFilter.GaussianBlur(h * .007)))
    if rng.random() < .55:
        bokeh = Image.new("RGB", (w, h), (0, 0, 0))
        bd = ImageDraw.Draw(bokeh)
        for _ in range(22):
            x, y, r = rng.randrange(w), rng.randrange(int(h * .35), int(h * .9)), rng.randrange(3, max(5, h // 34))
            c = _hex(rng.choice([colors[2], colors[3], "#ffdcb0"])) * .42
            bd.ellipse((x - r, y - r, x + r, y + r), fill=tuple(map(int, c)))
        base = _add_light(base, bokeh.filter(ImageFilter.GaussianBlur(4)))
    return base


def _wilderness(w: int, h: int, colors: list[str], rng: random.Random, cool: bool) -> Image.Image:
    base = _atmosphere(_gradient(w, h, colors[:3], 0.6), rng, 0.72)
    base = _add_light(base, _glow_layer((w, h), [(w * rng.uniform(.22, .8), h * .22, h * .38, colors[3], .3)], h * .08))
    d = ImageDraw.Draw(base, "RGBA")
    if cool and rng.random() < .48:
        ribbon = Image.new("RGB", (w, h), (0, 0, 0))
        rd = ImageDraw.Draw(ribbon)
        for k in range(3):
            pts = []
            phase = rng.uniform(0, .6)
            for x in range(0, w + 6, 6):
                t = x / w
                y = h * (.16 + .08 * k) + math.sin(t * (4.4 + k) + phase) * h * .09 + t * h * .11
                pts.append((x, y))
            col = _hex(["#53f2c4", "#6ba8ff", "#a26cf2"][k]) * .42
            for i in range(len(pts) - 1):
                rd.line((pts[i], pts[i + 1]), fill=tuple(map(int, col)), width=max(6, h // 11))
        base = _add_light(base, ribbon.filter(ImageFilter.GaussianBlur(h * .034)))
        d = ImageDraw.Draw(base, "RGBA")
        for _ in range(100):
            x, y = rng.randrange(w), rng.randrange(int(h * .58))
            r = rng.choice([1, 1, 1, 2])
            d.ellipse((x, y, x + r, y + r), fill=(238, 247, 255, rng.randrange(70, 210)))
    for layer in range(3):
        base_y = h * (.67 + layer * .11)
        fill = tuple(int(v * (.24 - layer * .06)) for v in _hex(colors[0])) + (255,)
        for _ in range(65 + layer * 20):
            x = rng.randrange(-10, w + 10)
            th = rng.randrange(int(h * .07), int(h * .27))
            tw = rng.randrange(max(3, int(w * .008)), max(7, int(w * .032)))
            d.polygon([(x, base_y - th), (x - tw, base_y + h * .09), (x + tw, base_y + h * .09)], fill=fill)
    d.rectangle((0, int(h * .86), w, h), fill=(*tuple(int(v * .35) for v in _hex(colors[1])), 170))
    mist = _glow_layer((w, h), [(w // 2, int(h * .75), int(w * .6), colors[2], .13)], h * .065)
    return _add_light(base, mist)


def _architecture(w: int, h: int, colors: list[str], rng: random.Random, cool: bool) -> Image.Image:
    base = _gradient(w, h, colors[:3], 0.45)
    base = _add_light(base, _glow_layer((w, h), [(w * .76, h * .25, h * .55, colors[3], .28)], h * .08))
    d = ImageDraw.Draw(base, "RGBA")
    ink = tuple(int(v * .34) for v in _hex(colors[0]))
    cream = tuple(int(v * .95) for v in _hex(colors[3]))
    if rng.random() < .5:
        mid = tuple(int(v * .58 + k * 15) for k, v in enumerate(_hex(colors[1])))
        for i in range(6):
            inset = i * w * .058
            box = (inset + w * .06, h * .2 + i * h * .055, w - inset - w * .06, h * 1.05)
            d.rounded_rectangle(box, radius=int(w * .26), fill=(*ink, 240) if i % 2 else None, outline=(*cream, 230) if i % 2 else (*ink, 240), width=max(3, int(w * .011)))
            cut = (box[0] + w * .04, box[1] + h * .12, box[2] - w * .04, box[3] - h * .02)
            d.ellipse(cut, fill=(*mid, 255))
            d.rectangle((cut[0], cut[1] + (cut[3] - cut[1]) * .5, cut[2], cut[3]), fill=(*mid, 255))
    else:
        vx, vy = w * rng.uniform(.35, .65), h * rng.uniform(.35, .58)
        for i in range(7):
            t = i / 6
            inset = w * (.03 + t * .17)
            col = tuple(int(c) for c in (_hex(colors[1]) * (1 - t) + _hex(colors[3]) * t))
            d.rectangle((inset, h * (.24 + t * .12), w - inset, h * (.86 - t * .04)), outline=(*col, 230), width=max(3, int(w * .014)))
        dark = tuple(int(v * .35) for v in _hex(colors[0]))
        d.polygon([(vx, vy), (w, 0), (w, h)], fill=(*dark, 225))
        for i in range(10):
            x = w * (.46 + .06 * i)
            col = tuple(int(v * .65 + k * 15) for k, v in enumerate(_hex(colors[2])))
            d.line((vx, vy, x, h), fill=(*col, 220), width=max(2, int(w * .008)))
        for i in range(6):
            y = h * (.64 + .06 * i)
            d.line((w * .43, y - 8, w, y), fill=(18, 25, 38, rng.randrange(70, 140)), width=2)
    px, py = w * rng.uniform(.2, .8), h * .8
    d.ellipse((px - h * .025, py - h * .11, px + h * .025, py - h * .06), fill=(16, 20, 28, 220))
    d.rounded_rectangle((px - h * .045, py - h * .066, px + h * .045, py + h * .06), radius=int(h * .026), fill=(16, 20, 28, 225))
    return base.filter(ImageFilter.GaussianBlur(.3))


SCENES = [_mountains, _ocean, _dunes, _city, _wilderness, _architecture]
ASPECTS = [1.5, 1.5, 1.33, 1.0, 0.78, 0.75, 1.78, 1.0, 0.8]


def generate_demo_gallery(out_dir: str | Path, count: int = 61, *, force: bool = False) -> list[str]:
    """Create ``count`` deterministic JPGs and return their paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    marker = out / f".count-{count}"
    existing = sorted(out.glob("demo-*.jpg"))
    if not force and len(existing) >= count and marker.exists():
        return [str(p) for p in existing[:count]]
    rng = random.Random(20261225)
    order = ["arctic", "cobalt", "mist", "jade", "lagoon", "violet", "rose", "ember", "amber", "desert", "gold", "electric"]
    paths: list[str] = []
    for i in range(count):
        pname = order[i % len(order)] if i < 48 else order[(i * 5 + 3) % len(order)]
        colors = PALETTES[pname]
        cool = pname in order[:6]
        aspect = ASPECTS[(i * 3 + rng.randrange(2)) % len(ASPECTS)]
        long_side = 720
        w, h = (long_side, int(round(long_side / aspect))) if aspect >= 1 else (int(round(long_side * aspect)), long_side)
        # Each repeat of a palette advances the scene, so the 61-image gallery
        # contains distinct scene/colour pairings instead of a short visual loop.
        scene = SCENES[(i * 5 + i // len(order)) % len(SCENES)]
        im = scene(w, h, colors, random.Random(9000 + i * 137), cool)
        path = out / f"demo-{i + 1:03d}.jpg"
        _finish(im, rng, path)
        paths.append(str(path))
    marker.write_text("Yearly Photo procedurally generated gallery", encoding="utf-8")
    return paths


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="resources/demo_photos")
    parser.add_argument("--count", type=int, default=61)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    print("\n".join(generate_demo_gallery(args.out, args.count, force=args.force)))
