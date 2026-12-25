"""Year typography, custom digit outlines and layered material rendering.

Coordinates in a project snapshot are normalized to the poster canvas.
``render_year_layer`` returns a full-canvas RGBA Pillow image whose alpha
channel is transparent everywhere except the year artwork and its effects.
"""

from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw

try:  # OpenCV is optional at runtime; SciPy is used as a compatible fallback.
    import cv2
except Exception:  # pragma: no cover - exercised only on minimal installs
    cv2 = None

from .fonts import load_font


Color = tuple[float, float, float]


STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "classic": {
        "id": "classic",
        "glyph": "square",
        "fill": "gradient",
        "colorMode": "per-digit",
        "colors": ["#7894ad", "#c8b69f", "#e8c69e", "#fbe7d0"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": 0.0,
        "weight": 1.0,
        "shadow": 1.0,
        "shadowColor": "#05070c",
        "shadowOpacity": 0.58,
        "shadowBlur": 1.0,
        "shadowOffset": [0.032, 0.044],
        "bevel": 1.0,
        "glow": 0.0,
    },
    "simple-gradient": {
        "id": "simple-gradient",
        "glyph": "square",
        "fill": "gradient",
        "colorMode": "global",
        "colors": ["#ff7698", "#ffb56f", "#ffe36e"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": 0.02,
        "weight": 1.0,
        "shadow": 0.28,
        "shadowColor": "#170b10",
        "shadowOpacity": 0.40,
        "bevel": 0.10,
        "glow": 0.0,
    },
    "pure-white": {
        "id": "pure-white",
        "glyph": "sans",
        "fill": "solid",
        "colors": ["#ffffff"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": 0.0,
        "weight": 1.0,
        "shadow": 0.34,
        "shadowColor": "#000000",
        "shadowOpacity": 0.48,
        "shadowBlur": 1.1,
        "shadowOffset": [0.025, 0.038],
        "bevel": 0.0,
        "glow": 0.0,
    },
    "soft-rounded": {
        "id": "soft-rounded",
        "glyph": "rounded",
        "fill": "gradient",
        "colorMode": "global",
        "colors": ["#ffc0b4", "#ffeccf"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": 0.015,
        "weight": 1.0,
        "shadow": 0.38,
        "shadowColor": "#422429",
        "shadowOpacity": 0.30,
        "shadowBlur": 1.0,
        "bevel": 0.42,
        "glow": 0.22,
        "glowColor": "#ffe9d2",
    },
    "outline": {
        "id": "outline",
        "glyph": "sans",
        "fill": "outline",
        "colors": ["#ffffff"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 1.0,
        "tracking": 0.01,
        "weight": 1.0,
        "shadow": 0.20,
        "shadowColor": "#000000",
        "shadowOpacity": 0.32,
        "bevel": 0.0,
        "glow": 0.0,
    },
    "champagne": {
        "id": "champagne",
        "glyph": "serif",
        "fill": "gradient",
        "colorMode": "global",
        "colors": [
            "#6b4823",
            "#c9984f",
            "#fff1bd",
            "#b8843f",
            "#f4d99a",
        ],
        "angle": 18,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": -0.01,
        "weight": 1.0,
        "shadow": 0.48,
        "shadowColor": "#1b1208",
        "shadowOpacity": 0.48,
        "bevel": 0.68,
        "glow": 0.10,
        "glowColor": "#ffe2a1",
    },
    "retro-print": {
        "id": "retro-print",
        "glyph": "slab",
        "fill": "solid",
        "colors": ["#f7ead2"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": 0.0,
        "weight": 1.0,
        "shadow": 1.12,
        "shadowColor": "#9c352b",
        "shadowOpacity": 0.90,
        "shadowBlur": 0.0,
        "shadowOffset": [0.042, 0.050],
        "shadowHard": True,
        "bevel": 0.08,
        "glow": 0.0,
    },
    "digital-clock": {
        "id": "digital-clock",
        "glyph": "seven",
        "fill": "solid",
        "colors": ["#69f5ff"],
        "angle": 0,
        "opacity": 1.0,
        "stroke": 0.0,
        "tracking": 0.045,
        "weight": 1.0,
        "shadow": 0.16,
        "shadowColor": "#001419",
        "shadowOpacity": 0.50,
        "bevel": 0.20,
        "glow": 1.25,
        "glowColor": "#37dcff",
    },
}

STYLE_ALIASES: dict[str, str] = {
    "classic": "classic",
    "classic-3d": "classic",
    "3d": "classic",
    "经典立体": "classic",
    "simple-gradient": "simple-gradient",
    "minimal-gradient": "simple-gradient",
    "minimal": "simple-gradient",
    "gradient": "simple-gradient",
    "简约渐变": "simple-gradient",
    "pure-white": "pure-white",
    "minimal-white": "pure-white",
    "white": "pure-white",
    "极简纯白": "pure-white",
    "soft-rounded": "soft-rounded",
    "soft-round": "soft-rounded",
    "rounded-soft": "soft-rounded",
    "soft-glow": "soft-rounded",
    "圆润柔光": "soft-rounded",
    "outline": "outline",
    "hollow": "outline",
    "stroke": "outline",
    "空心描边": "outline",
    "champagne": "champagne",
    "metal": "champagne",
    "champagne-metal": "champagne",
    "香槟金属": "champagne",
    "retro-print": "retro-print",
    "retro": "retro-print",
    "print": "retro-print",
    "复古印刷": "retro-print",
    "digital-clock": "digital-clock",
    "digital": "digital-clock",
    "clock": "digital-clock",
    "seven-seg": "digital-clock",
    "电子时钟": "digital-clock",
}

GLYPHS = ("square", "rounded", "sans", "serif", "slab", "seven")

_SEGMENTS: dict[str, tuple[str, ...]] = {
    "0": ("A", "B", "C", "D", "E", "F"),
    "1": ("B", "C"),
    "2": ("A", "B", "G", "E", "D"),
    "3": ("A", "B", "G", "C", "D"),
    "4": ("F", "G", "B", "C"),
    "5": ("A", "F", "G", "C", "D"),
    "6": ("A", "F", "G", "E", "C", "D"),
    "7": ("A", "B", "C"),
    "8": ("A", "B", "C", "D", "E", "F", "G"),
    "9": ("A", "B", "C", "D", "F", "G"),
}


def get_style_presets() -> dict[str, dict[str, Any]]:
    """Return deep copies so callers can safely adjust preset parameters."""

    return deepcopy(STYLE_PRESETS)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _as_float(value: Any, default: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _parse_color(value: Any, default: Color = (1.0, 1.0, 1.0)) -> Color:
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        if text.startswith("#"):
            raw = text[1:]
            if len(raw) in (3, 4):
                raw = "".join(ch * 2 for ch in raw[:3])
            elif len(raw) in (6, 8):
                raw = raw[:6]
            else:
                return default
            try:
                return tuple(int(raw[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]
            except ValueError:
                return default
        if "," in text:
            parts = [part.strip() for part in text.split(",")]
            if len(parts) >= 3:
                try:
                    nums = [float(part) for part in parts[:3]]
                    if max(nums) > 1.0:
                        nums = [num / 255.0 for num in nums]
                    return tuple(_clamp(num, 0.0, 1.0) for num in nums)  # type: ignore[return-value]
                except ValueError:
                    return default
        named = {
            "white": (1.0, 1.0, 1.0),
            "black": (0.0, 0.0, 0.0),
            "red": (1.0, 0.0, 0.0),
            "green": (0.0, 0.5, 0.0),
            "blue": (0.0, 0.0, 1.0),
            "transparent": (0.0, 0.0, 0.0),
        }
        return named.get(text.lower(), default)
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        try:
            nums = [float(item) for item in value[:3]]
        except (TypeError, ValueError):
            return default
        if len(nums) < 3:
            return default
        if max(nums) > 1.0:
            nums = [num / 255.0 for num in nums]
        return tuple(_clamp(num, 0.0, 1.0) for num in nums)  # type: ignore[return-value]
    return default


def _resolve_style(year: Mapping[str, Any]) -> dict[str, Any]:
    raw_style = year.get("style")
    style_in = dict(raw_style) if isinstance(raw_style, Mapping) else {}
    style_id = style_in.get("id") or year.get("styleId") or "classic"
    canonical = STYLE_ALIASES.get(str(style_id).strip().lower(), str(style_id).strip().lower())
    if canonical not in STYLE_PRESETS:
        canonical = STYLE_ALIASES.get(str(style_id).strip(), "classic")
    resolved = deepcopy(STYLE_PRESETS.get(canonical, STYLE_PRESETS["classic"]))
    resolved.update(style_in)
    resolved["id"] = canonical

    glyph = str(resolved.get("glyph", "square")).strip().lower()
    resolved["glyph"] = glyph if glyph in GLYPHS else "square"
    fill = str(resolved.get("fill", "gradient")).strip().lower()
    if fill in ("none", "stroke"):
        fill = "outline"
    if fill not in ("gradient", "solid", "outline"):
        fill = "gradient" if len(resolved.get("colors") or []) > 1 else "solid"
    resolved["fill"] = fill

    colors_in = resolved.get("colors")
    if isinstance(colors_in, (str, bytes)) or not isinstance(colors_in, Sequence):
        colors_in = [colors_in] if colors_in is not None else ["#ffffff"]
    if not colors_in:
        colors_in = ["#ffffff"]
    resolved["_colors"] = [_parse_color(item, (1.0, 1.0, 1.0)) for item in colors_in]
    return resolved


def _resolve_output_size(width: Any, height: Any) -> tuple[int, int]:
    try:
        w = int(width)
        h = int(height)
    except (TypeError, ValueError) as exc:
        raise ValueError("width 和 height 必须是正整数") from exc
    if w <= 0 or h <= 0:
        raise ValueError("width 和 height 必须是正整数")
    return w, h


def _quality_scale(quality: Any) -> int:
    if isinstance(quality, str):
        return 1 if quality.strip().lower() in {"draft", "fast", "low"} else 2
    value = _as_float(quality, 1.0)
    return 1 if value < 0.65 else 2


def _distance_transform(mask: np.ndarray) -> np.ndarray:
    mask_u8 = np.ascontiguousarray(mask, dtype=np.uint8)
    if cv2 is not None:
        # OpenCV expects non-zero foreground and returns float32 distances.
        dist = cv2.distanceTransform(mask_u8, cv2.DIST_L2, 5)
        return np.asarray(dist, dtype=np.float32)
    from scipy.ndimage import distance_transform_edt

    return distance_transform_edt(mask_u8).astype(np.float32, copy=False)


def _gaussian_blur(array: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0.01:
        return np.asarray(array, dtype=np.float32)
    source = np.ascontiguousarray(array, dtype=np.float32)
    if cv2 is not None:
        return cv2.GaussianBlur(
            source,
            (0, 0),
            sigmaX=float(sigma),
            sigmaY=float(sigma),
            borderType=cv2.BORDER_CONSTANT,
        )
    from scipy.ndimage import gaussian_filter

    return gaussian_filter(source, sigma=sigma, mode="constant", cval=0.0)


def _scaled_int(value: float, low: int = 1) -> int:
    return max(low, int(round(value)))


def _segment_rectangles(
    box: tuple[int, int, int, int],
    segments: Sequence[str],
    thickness_h: float,
    thickness_v: float,
) -> list[tuple[int, int, int, int]]:
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = y1 - y0
    mid = (y0 + y1) / 2.0
    th = min(thickness_h, h * 0.44)
    tv = min(thickness_v, w * 0.48)

    rects: dict[str, tuple[float, float, float, float]] = {
        "A": (x0, y0, x1, y0 + th),
        "D": (x0, y1 - th, x1, y1),
        "G": (x0, mid - th / 2.0, x1, mid + th / 2.0),
        "B": (x1 - tv, y0, x1, mid + th / 2.0),
        "C": (x1 - tv, mid - th / 2.0, x1, y1),
        "F": (x0, y0, x0 + tv, mid + th / 2.0),
        "E": (x0, mid - th / 2.0, x0 + tv, y1),
    }
    return [tuple(int(round(v)) for v in rects[seg]) for seg in segments]  # type: ignore[misc]


def _draw_block_digit(
    draw: ImageDraw.ImageDraw,
    kind: str,
    char: str,
    box: tuple[int, int, int, int],
    weight: float,
) -> None:
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)
    segments = _SEGMENTS.get(char)
    if not segments:
        return

    wd = _clamp(weight - 1.0, -0.55, 1.35)
    th = h * _clamp(0.215 + 0.055 * wd, 0.11, 0.43)
    if char == "1":
        tv = w * _clamp(0.41 + 0.07 * wd, 0.22, 0.68)
    else:
        tv = w * _clamp(0.30 + 0.065 * wd, 0.16, 0.51)

    if kind == "square":
        for rect in _segment_rectangles(box, segments, th, tv):
            draw.rectangle(rect, fill=255)
        return

    # Rounded bars overlap at the joints, so the outside silhouette stays clean.
    mid = (y0 + y1) / 2.0
    radius = max(1, int(round(min(th, tv) * 0.42)))
    if char == "1":
        draw.rounded_rectangle((x1 - tv, y0, x1, y1), radius=radius, fill=255)
        return

    def rr(bounds: tuple[float, float, float, float]) -> None:
        xa, ya, xb, yb = (int(round(v)) for v in bounds)
        if xb - xa < 2 or yb - ya < 2:
            return
        draw.rounded_rectangle(
            (xa, ya, xb, yb),
            radius=min(radius, max(1, (xb - xa - 1) // 2), max(1, (yb - ya - 1) // 2)),
            fill=255,
        )

    if "A" in segments:
        rr((x0, y0, x1, y0 + th))
    if "G" in segments:
        rr((x0, mid - th / 2.0, x1, mid + th / 2.0))
    if "D" in segments:
        rr((x0, y1 - th, x1, y1))

    # Side bars start beneath horizontal bars and therefore hide their end caps.
    if "B" in segments:
        top = y0 + th * 0.42 if "A" in segments else y0
        rr((x1 - tv, top, x1, mid + th * 0.25))
    if "C" in segments:
        bottom = y1 - th * 0.42 if "D" in segments else y1
        rr((x1 - tv, mid - th * 0.25, x1, bottom))
    if "F" in segments:
        top = y0 + th * 0.42 if "A" in segments else y0
        rr((x0, top, x0 + tv, mid + th * 0.25))
    if "E" in segments:
        bottom = y1 - th * 0.42 if "D" in segments else y1
        rr((x0, mid - th * 0.25, x0 + tv, bottom))


def _draw_seven_segment_digit(
    draw: ImageDraw.ImageDraw,
    char: str,
    box: tuple[int, int, int, int],
    weight: float,
) -> None:
    segments = _SEGMENTS.get(char)
    if not segments:
        return
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)
    wd = _clamp(weight - 1.0, -0.65, 1.45)
    t = h * _clamp(0.185 + 0.04 * wd, 0.10, 0.30)
    t = min(t, w * 0.46)
    if t < 1.5:
        t = max(1.0, min(w, h) * 0.2)
    gap = max(1.0, h * 0.048)
    cut = max(1.0, t * 0.46)
    mid = (y0 + y1) / 2.0

    def horizontal(xa: float, xb: float, yc: float) -> None:
        xa2, xb2, half = xa, xb, t / 2.0
        if xb2 - xa2 < cut * 2.2:
            cut2 = max(1.0, (xb2 - xa2) * 0.25)
        else:
            cut2 = cut
        points = [
            (xa2 + cut2, yc - half),
            (xb2 - cut2, yc - half),
            (xb2, yc),
            (xb2 - cut2, yc + half),
            (xa2 + cut2, yc + half),
            (xa2, yc),
        ]
        draw.polygon([(int(round(px)), int(round(py))) for px, py in points], fill=255)

    def vertical(xc: float, ya: float, yb: float) -> None:
        ya2, yb2, half = ya, yb, t / 2.0
        cut2 = cut if yb2 - ya2 >= cut * 2.2 else max(1.0, (yb2 - ya2) * 0.25)
        points = [
            (xc - half, ya2 + cut2),
            (xc, ya2),
            (xc + half, ya2 + cut2),
            (xc + half, yb2 - cut2),
            (xc, yb2),
            (xc - half, yb2 - cut2),
        ]
        draw.polygon([(int(round(px)), int(round(py))) for px, py in points], fill=255)

    if "A" in segments:
        horizontal(x0 + gap * 0.55, x1 - gap * 0.55, y0 + t / 2.0)
    if "G" in segments:
        horizontal(x0 + gap * 0.55, x1 - gap * 0.55, mid)
    if "D" in segments:
        horizontal(x0 + gap * 0.55, x1 - gap * 0.55, y1 - t / 2.0)

    has_top = "A" in segments
    has_mid = "G" in segments
    has_bottom = "D" in segments
    upper_start = y0 + (t * 0.54 if has_top else 0.0) + gap * 0.18
    upper_end = mid - (t * 0.54 + gap * 0.18 if has_mid else gap * 0.32)
    lower_start = mid + (t * 0.54 + gap * 0.18 if has_mid else gap * 0.32)
    lower_end = y1 - (t * 0.54 if has_bottom else 0.0) - gap * 0.18
    if "B" in segments and upper_end > upper_start:
        vertical(x1 - t / 2.0, upper_start, upper_end)
    if "C" in segments and lower_end > lower_start:
        vertical(x1 - t / 2.0, lower_start, lower_end)
    if "F" in segments and upper_end > upper_start:
        vertical(x0 + t / 2.0, upper_start, upper_end)
    if "E" in segments and lower_end > lower_start:
        vertical(x0 + t / 2.0, lower_start, lower_end)


def _custom_advance_weights(text: str) -> list[float]:
    weights: list[float] = []
    for char in text:
        if char == "1":
            weights.append(0.72)
        elif char in _SEGMENTS:
            weights.append(1.0)
        elif char.isspace():
            weights.append(0.45)
        else:
            weights.append(0.62)
    return weights


def _draw_custom_text(
    mask: Image.Image,
    *,
    glyph: str,
    text: str,
    body: tuple[int, int, int, int],
    weight: float,
    tracking: float,
    scale: int,
) -> list[tuple[float, float, float, float]]:
    x0, y0, bw, bh = body
    n = len(text)
    if n == 0:
        return []
    weights = _custom_advance_weights(text)
    gap_ratio = _clamp(0.07 + tracking * 0.25, -0.22, 0.48)
    total_gap = gap_ratio * bh * max(0, n - 1)
    if total_gap < -bw * 0.35:
        total_gap = -bw * 0.35
    if total_gap > bw * 0.68 and n > 1:
        total_gap = bw * 0.68
    available = max(1.0, bw - total_gap)
    unit = available / max(1e-6, sum(max(0.1, w) for w in weights))
    gap = total_gap / max(1, n - 1) if n > 1 else 0.0

    draw = ImageDraw.Draw(mask)
    boxes: list[tuple[float, float, float, float]] = []
    cursor = float(x0)
    for char, advance_weight in zip(text, weights):
        digit_w = max(1.0, unit * max(0.1, advance_weight))
        left = int(round(cursor))
        right = int(round(cursor + digit_w))
        right = max(left + 1, right)
        box = (left, y0, right, y0 + bh)
        if char in _SEGMENTS:
            if glyph == "seven":
                _draw_seven_segment_digit(draw, char, box, weight)
            else:
                _draw_block_digit(draw, glyph, char, box, weight)
        boxes.append((left / scale, y0 / scale, right / scale, (y0 + bh) / scale))
        cursor += digit_w + gap
    return boxes


def _draw_font_text(
    mask: Image.Image,
    *,
    glyph: str,
    text: str,
    body: tuple[int, int, int, int],
    weight: float,
    tracking: float,
    scale: int,
) -> list[tuple[float, float, float, float]]:
    x0, y0, bw, bh = body
    if not text:
        return []
    probe = load_font(glyph, 1000)
    gap = _clamp(tracking * 0.25 * 1000.0, -700.0, 1300.0)
    cursor = 0.0
    entries: list[tuple[str, float, tuple[int, int, int, int]]] = []
    for char in text:
        bbox = probe.getbbox(char)
        entries.append((char, cursor, bbox))
        advance = probe.getlength(char)
        if advance <= 0:
            advance = 400.0 if char.isspace() else 620.0
        cursor += advance + gap

    nonempty = [
        (cur, bbox)
        for _, cur, bbox in entries
        if bbox[2] > bbox[0] and bbox[3] > bbox[1]
    ]
    if not nonempty:
        return [(x0 / scale, y0 / scale, (x0 + bw) / scale, (y0 + bh) / scale) for _ in text]

    min_x = min(cur + bbox[0] for cur, bbox in nonempty)
    max_x = max(cur + bbox[2] for cur, bbox in nonempty)
    min_y = min(bbox[1] for _, bbox in nonempty)
    max_y = max(bbox[3] for _, bbox in nonempty)
    natural_w = max(1.0, max_x - min_x)
    natural_h = max(1.0, max_y - min_y)

    font_px_final = max(1.0, probe.size)
    extra_weight = max(0.0, weight - 1.0)
    safe_px = extra_weight * 0.021 * (bh / scale)
    safe = min(bw * 0.06, safe_px * scale)
    fit_w = max(1.0, bw - safe * 2.0)
    fit_h = max(1.0, bh - safe * 2.0)
    factor = min(fit_w / natural_w, fit_h / natural_h)
    font_size = max(1.0, font_px_final * factor)
    font = load_font(glyph, int(round(font_size)))

    origin_x = x0 + (bw - natural_w * factor) / 2.0 - min_x * factor
    origin_y = y0 + (bh - natural_h * factor) / 2.0 - min_y * factor
    stroke_width_px = int(round(extra_weight * 0.018 * font_size))
    draw = ImageDraw.Draw(mask)
    boxes: list[tuple[float, float, float, float]] = []
    for char, cur, bbox in entries:
        gx = origin_x + cur * factor
        if char.strip():
            draw.text(
                (int(round(gx)), int(round(origin_y))),
                char,
                font=font,
                fill=255,
                stroke_width=stroke_width_px,
                stroke_fill=255,
            )
        boxes.append(
            (
                (gx + bbox[0] * factor) / scale,
                (origin_y + bbox[1] * factor) / scale,
                (gx + bbox[2] * factor) / scale,
                (origin_y + bbox[3] * factor) / scale,
            )
        )
    return boxes


def _interpolate_stops(t: np.ndarray, colors: Sequence[Color]) -> np.ndarray:
    if len(colors) == 1:
        return np.broadcast_to(np.asarray(colors[0], dtype=np.float32), t.shape + (3,)).copy()
    scaled = np.clip(t, 0.0, 1.0) * (len(colors) - 1)
    index = np.floor(scaled).astype(np.int32)
    index = np.minimum(index, len(colors) - 2)
    frac = (scaled - index).astype(np.float32)
    palette = np.asarray(colors, dtype=np.float32)
    return palette[index] * (1.0 - frac[..., None]) + palette[index + 1] * frac[..., None]


def _directional_bevel(
    dist: np.ndarray,
    bevel_width: float,
    y0: int,
    y1: int,
) -> np.ndarray:
    height, width = dist.shape
    ya = max(0, y0 - 1)
    yb = min(height, y1 + 1)
    patch = dist[ya:yb, :]
    if y0 == 0:
        patch = np.pad(patch, ((1, 0), (0, 0)), mode="constant")
    if y1 == height:
        patch = np.pad(patch, ((0, 1), (0, 0)), mode="constant")

    ramp = np.clip(patch / max(1.0, bevel_width), 0.0, 1.0)
    ramp = ramp * ramp * (3.0 - 2.0 * ramp)
    if cv2 is not None:
        source = np.ascontiguousarray(ramp, dtype=np.float32)
        gx = cv2.Sobel(source, cv2.CV_32F, 1, 0, ksize=3, scale=1.0 / 8.0)
        gy = cv2.Sobel(source, cv2.CV_32F, 0, 1, ksize=3, scale=1.0 / 8.0)
    else:
        gy, gx = np.gradient(ramp)
    directional = (gx + gy) * (0.70710678 * bevel_width / 1.5)
    directional = np.clip(directional, -1.0, 1.0)
    start = y0 - ya
    return np.asarray(directional[start : start + (y1 - y0)], dtype=np.float32)


def _outer_color_field(
    *,
    style: Mapping[str, Any],
    text: str,
    boxes: Sequence[tuple[float, float, float, float]],
    mat_x: int,
    mat_y: int,
    y0: int,
    y1: int,
    core_rect: tuple[int, int, int, int],
    mat_w: int,
    pad: int,
    stroke_core_cov: np.ndarray | None,
) -> np.ndarray:
    colors: Sequence[Color] = style["_colors"]
    fill = style["fill"]
    core_left, core_top, core_w, core_h = core_rect
    rows = y1 - y0
    xloc = np.arange(mat_w, dtype=np.float32)
    global_x = float(mat_x) + xloc + 0.5
    u_global = np.clip((global_x - core_left) / max(1, core_w), 0.0, 1.0)
    global_y = float(mat_y) + np.arange(y0, y1, dtype=np.float32) + 0.5
    v_global = np.clip((global_y - core_top) / max(1, core_h), 0.0, 1.0)
    angle = math.radians(_as_float(style.get("angle"), 0.0))
    sin_a = math.sin(angle)
    cos_a = math.cos(angle)

    if fill == "solid" or len(colors) == 1:
        rgb = np.empty((rows, mat_w, 3), dtype=np.float32)
        rgb[:] = np.asarray(colors[0], dtype=np.float32)
    else:
        mode = str(style.get("colorMode", "auto")).strip().lower()
        per_digit = mode in {"per-digit", "per_digit", "digit", "digits"}
        if mode == "auto":
            per_digit = len(colors) == len(text) and len(text) > 1

        if per_digit and len(boxes) == len(text):
            digit_colors = [colors[index % len(colors)] for index in range(len(text))]
            palette = np.asarray(digit_colors, dtype=np.float32)
            lefts = np.asarray([_as_float(box[0], pad) for box in boxes], dtype=np.float32)
            rights = np.asarray([_as_float(box[2], pad + core_w) for box in boxes], dtype=np.float32)
            widths = np.maximum(1.0, rights - lefts)
            centers = (lefts + rights) * 0.5
            boundaries = (centers[:-1] + centers[1:]) * 0.5
            col_index = np.searchsorted(boundaries, xloc + 0.5, side="right").astype(np.int32)
            col_index = np.clip(col_index, 0, len(text) - 1)
            digit_left = lefts[col_index]
            digit_w = widths[col_index]
            u_local = np.clip((xloc - digit_left + 0.5) / digit_w, 0.0, 1.0)
            t_local = (
                0.5
                + (u_local[None, :] - 0.5) * sin_a
                + (v_global[:, None] - 0.5) * cos_a
            )
            t_local = np.clip(t_local, 0.0, 1.0)
            base = palette[col_index][None, :, :]
            sheen = _clamp(_as_float(style.get("sheen"), 0.0), -1.0, 2.0)
            lighten = _clamp(
                _as_float(style.get("gradientLight", 0.14), 0.14) + 0.13 * sheen,
                0.0,
                0.65,
            )
            darken = _clamp(
                _as_float(style.get("gradientDark", 0.12), 0.12) - 0.05 * sheen,
                0.0,
                0.60,
            )
            white = np.asarray((1.0, 0.985, 0.95), dtype=np.float32)
            black = np.asarray((0.025, 0.025, 0.03), dtype=np.float32)
            bright = base * (1.0 - lighten) + white * lighten
            dark = base * (1.0 - darken) + black * darken
            rgb = bright * (1.0 - t_local[..., None]) + dark * t_local[..., None]
            rgb = rgb.astype(np.float32, copy=False)
        else:
            t = (
                0.5
                + (u_global[None, :] - 0.5) * sin_a
                + (v_global[:, None] - 0.5) * cos_a
            )
            rgb = _interpolate_stops(t, colors)

    if stroke_core_cov is not None:
        stroke_color = _parse_color(
            style.get("strokeColor"),
            _parse_color(style.get("colors", ["#ffffff"])[0], (1.0, 1.0, 1.0))
            if isinstance(style.get("colors"), Sequence) and style.get("colors")
            else (1.0, 1.0, 1.0),
        )
        stroke = np.asarray(stroke_color, dtype=np.float32)
        cc = stroke_core_cov[y0:y1, :, None]
        rgb = rgb * cc + stroke[None, None, :] * (1.0 - cc)
    return np.asarray(rgb, dtype=np.float32, copy=False)


def _render_material(
    *,
    style: Mapping[str, Any],
    text: str,
    boxes: Sequence[tuple[float, float, float, float]],
    outer_cov: np.ndarray,
    core_cov: np.ndarray,
    outer_bool: np.ndarray,
    stroke_core_cov: np.ndarray | None,
    mat_x: int,
    mat_y: int,
    core_rect: tuple[int, int, int, int],
    pad: int,
) -> np.ndarray:
    mh, mw = outer_cov.shape
    material = np.zeros((mh, mw, 4), dtype=np.uint8)
    bevel_strength = _clamp(_as_float(style.get("bevel"), 0.0), 0.0, 2.5)
    sheen = _clamp(_as_float(style.get("sheen"), 0.0), -1.0, 2.0)
    if abs(sheen) > 0.01:
        bevel_strength = max(bevel_strength, 0.28 * abs(sheen))
    core_w = max(1, core_rect[2])
    core_h = max(1, core_rect[3])
    bevel_width = core_h * 0.05 * bevel_strength
    if bevel_width > min(core_w, core_h) * 0.26:
        bevel_width = min(core_w, core_h) * 0.26
    use_bevel = bevel_strength > 0.025 and bevel_width >= 0.8
    dist = _distance_transform(outer_bool) if use_bevel else None

    white = np.asarray((1.0, 0.985, 0.94), dtype=np.float32)
    dark = np.asarray((0.018, 0.022, 0.032), dtype=np.float32)
    tile_rows = 144
    for y0 in range(0, mh, tile_rows):
        y1 = min(mh, y0 + tile_rows)
        cov = outer_cov[y0:y1]
        rgb = _outer_color_field(
            style=style,
            text=text,
            boxes=boxes,
            mat_x=mat_x,
            mat_y=mat_y,
            y0=y0,
            y1=y1,
            core_rect=core_rect,
            mat_w=mw,
            pad=pad,
            stroke_core_cov=stroke_core_cov,
        )

        if use_bevel and dist is not None:
            d = dist[y0:y1]
            direction = _directional_bevel(dist, bevel_width, y0, y1)
            amp = min(bevel_strength, 1.25) * _clamp(1.0 + 0.22 * sheen, 0.45, 1.8)
            positive = np.clip(direction, 0.0, 1.0) * (0.52 * amp)
            negative = np.clip(-direction, 0.0, 1.0) * (0.48 * amp)
            rgb = rgb + (white[None, None, :] - rgb) * positive[..., None]
            rgb = rgb + (dark[None, None, :] - rgb) * negative[..., None]

            rim = np.exp(-d / max(1.0, bevel_width * 0.115))
            rim_pos = rim * np.clip(direction, 0.0, 1.0) * (
                (0.32 + 0.18 * max(0.0, sheen)) * amp
            )
            rim_neg = rim * np.clip(-direction, 0.0, 1.0) * (
                (0.23 + 0.08 * max(0.0, -sheen)) * amp
            )
            rgb = rgb + (white[None, None, :] - rgb) * rim_pos[..., None]
            rgb = rgb * (1.0 - rim_neg[..., None] * 0.55)

        np.clip(rgb, 0.0, 1.0, out=rgb)
        material[y0:y1, :, :3] = np.rint(rgb * 255.0).astype(np.uint8)
        material[y0:y1, :, 3] = np.rint(np.clip(cov, 0.0, 1.0) * 255.0).astype(np.uint8)
    return material


def _composite_constant_alpha(
    work: np.ndarray,
    *,
    roi_x: int,
    roi_y: int,
    pos_x: int,
    pos_y: int,
    alpha: np.ndarray,
    color: Color,
) -> None:
    if alpha.size == 0:
        return
    left = pos_x - roi_x
    top = pos_y - roi_y
    right = left + alpha.shape[1]
    bottom = top + alpha.shape[0]
    src_x0 = max(0, -left)
    src_y0 = max(0, -top)
    dst_x0 = max(0, left)
    dst_y0 = max(0, top)
    dst_x1 = min(work.shape[1], right)
    dst_y1 = min(work.shape[0], bottom)
    if dst_x1 <= dst_x0 or dst_y1 <= dst_y0:
        return
    src_x1 = src_x0 + (dst_x1 - dst_x0)
    src_y1 = src_y0 + (dst_y1 - dst_y0)
    sa = np.clip(alpha[src_y0:src_y1, src_x0:src_x1], 0.0, 1.0).astype(np.float32)
    if not np.any(sa > 0.0):
        return
    dst = work[dst_y0:dst_y1, dst_x0:dst_x1]
    da = dst[..., 3].astype(np.float32) / 255.0
    out_a = sa + da * (1.0 - sa)
    safe = np.maximum(out_a, 1e-6)
    src_rgb = np.asarray(color, dtype=np.float32)
    dst_rgb = dst[..., :3].astype(np.float32) / 255.0
    out_rgb = (
        src_rgb[None, None, :] * sa[..., None]
        + dst_rgb * (da * (1.0 - sa))[..., None]
    ) / safe[..., None]
    dst[..., :3] = np.rint(np.clip(out_rgb, 0.0, 1.0) * 255.0).astype(np.uint8)
    dst[..., 3] = np.rint(np.clip(out_a, 0.0, 1.0) * 255.0).astype(np.uint8)


def _composite_rgba(
    work: np.ndarray,
    *,
    roi_x: int,
    roi_y: int,
    pos_x: int,
    pos_y: int,
    source: np.ndarray,
) -> None:
    left = pos_x - roi_x
    top = pos_y - roi_y
    src_x0 = max(0, -left)
    src_y0 = max(0, -top)
    dst_x0 = max(0, left)
    dst_y0 = max(0, top)
    dst_x1 = min(work.shape[1], left + source.shape[1])
    dst_y1 = min(work.shape[0], top + source.shape[0])
    if dst_x1 <= dst_x0 or dst_y1 <= dst_y0:
        return
    strip = 192
    for y in range(dst_y0, dst_y1, strip):
        ye = min(dst_y1, y + strip)
        sy0 = src_y0 + (y - dst_y0)
        sy1 = sy0 + (ye - y)
        sx0 = src_x0
        sx1 = sx0 + (dst_x1 - dst_x0)
        src = source[sy0:sy1, sx0:sx1]
        dst = work[y:ye, dst_x0:dst_x1]
        sa = src[..., 3].astype(np.float32) / 255.0
        da = dst[..., 3].astype(np.float32) / 255.0
        out_a = sa + da * (1.0 - sa)
        safe = np.maximum(out_a, 1e-6)
        out_rgb = (
            (src[..., :3].astype(np.float32) / 255.0) * sa[..., None]
            + (dst[..., :3].astype(np.float32) / 255.0)
            * (da * (1.0 - sa))[..., None]
        ) / safe[..., None]
        dst[..., :3] = np.rint(np.clip(out_rgb, 0.0, 1.0) * 255.0).astype(np.uint8)
        dst[..., 3] = np.rint(np.clip(out_a, 0.0, 1.0) * 255.0).astype(np.uint8)


def _shadow_parameters(style: Mapping[str, Any], core_h: int) -> dict[str, Any] | None:
    raw = style.get("shadow", 0.0)
    raw_map: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
    level = _as_float(raw_map.get("strength", raw), 0.0)
    if level <= 0.015:
        return None
    scale = level**0.68
    offset_raw = raw_map.get("offset", style.get("shadowOffset", None))
    if "shadowX" in style or "shadowY" in style:
        ox = _as_float(style.get("shadowX"), 0.075)
        oy = _as_float(style.get("shadowY"), 0.10)
    elif isinstance(offset_raw, Sequence) and not isinstance(offset_raw, (str, bytes)) and len(offset_raw) >= 2:
        ox = _as_float(offset_raw[0], 0.032)
        oy = _as_float(offset_raw[1], 0.044)
    else:
        ox, oy = 0.032, 0.044
    dx = float(round(core_h * ox * scale))
    dy = float(round(core_h * oy * scale))
    blur_raw = _as_float(raw_map.get("blur", style.get("shadowBlur", 1.0)), 1.0)
    hard_flag = raw_map.get(
        "hard",
        style.get("hardShadow", style.get("shadowHard", False)),
    )
    hard = bool(hard_flag) or blur_raw <= 0.003
    if blur_raw <= 0.5:
        # Project presets store shadowBlur as a fraction of year height.
        sigma = 0.0 if hard else max(0.8, core_h * blur_raw * scale)
    else:
        sigma = 0.0 if hard else max(0.8, core_h * 0.042 * blur_raw * scale)
    base_opacity = _as_float(
        raw_map.get("opacity", style.get("shadowOpacity", 0.58)), 0.58
    )
    opacity = _clamp(base_opacity * min(level, 1.0), 0.0, 0.96)
    color = _parse_color(raw_map.get("color", style.get("shadowColor", "#05070c")), (0.0, 0.0, 0.0))
    return {"dx": dx, "dy": dy, "sigma": sigma, "opacity": opacity, "color": color, "hard": hard}


def _glow_parameters(style: Mapping[str, Any], core_h: int) -> dict[str, Any] | None:
    raw = style.get("glow", 0.0)
    raw_map: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
    level = _as_float(raw_map.get("strength", raw), 0.0)
    if level <= 0.025:
        return None
    sigma = core_h * 0.035 * _clamp(0.78 + 0.22 * min(level, 3.0), 0.7, 1.8)
    if raw_map.get("blur") is not None:
        sigma = max(1.0, raw_map.get("blur"))
    sigma = max(1.0, sigma)
    default_color = _parse_color(
        style.get("colors", ["#ffffff"])[0]
        if isinstance(style.get("colors"), Sequence) and style.get("colors")
        else "#ffffff",
        (1.0, 1.0, 1.0),
    )
    color = _parse_color(raw_map.get("color", style.get("glowColor")), default_color)
    return {"sigma": sigma, "level": level, "color": color}


def render_year_layer(
    width: int,
    height: int,
    year: Mapping[str, Any],
    *,
    quality: str | float = "preview",
) -> Image.Image:
    """Render the year as a full-canvas ``RGBA`` Pillow image.

    ``year["x"]``, ``year["y"]``, ``year["width"]`` and ``year["height"]`` use
    normalized canvas coordinates. ``x/y`` are the center of the year box;
    ``width/height`` are fractions of the poster width/height. Geometry,
    tracking and material effects scale from the resolved box.
    """

    canvas_w, canvas_h = _resolve_output_size(width, height)
    transparent = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    if not isinstance(year, Mapping):
        raise ValueError("year 必须是快照中的年份配置字典")
    text = str(year.get("text", year.get("year", "")))
    if not text:
        return transparent

    style = _resolve_style(year)
    year_opacity = _clamp(_as_float(year.get("opacity"), 1.0), 0.0, 1.0)
    style_opacity = _clamp(_as_float(style.get("opacity"), 1.0), 0.0, 1.0)
    opacity = year_opacity * style_opacity
    if opacity <= 0.001:
        return transparent

    cx = _as_float(year.get("x"), 0.5) * canvas_w
    cy = _as_float(year.get("y"), 0.5) * canvas_h
    box_w = _as_float(year.get("width"), 0.84) * canvas_w
    box_h = _as_float(year.get("height"), 0.22) * canvas_h
    if box_w <= 0.0 or box_h <= 0.0:
        return transparent

    core_w = _scaled_int(box_w)
    core_h = _scaled_int(box_h)
    core_left = int(round(cx - core_w / 2.0))
    core_top = int(round(cy - core_h / 2.0))
    if core_left >= canvas_w or core_top >= canvas_h or core_left + core_w <= 0 or core_top + core_h <= 0:
        return transparent

    weight = _clamp(_as_float(style.get("weight"), 1.0), 0.35, 2.5)
    tracking = _clamp(_as_float(style.get("tracking"), 0.0), -1.5, 2.0)
    fill = style["fill"]
    stroke_level = max(0.0, _as_float(style.get("stroke"), 0.0))
    if fill == "outline":
        if 0.0 < stroke_level <= 0.2:
            stroke_px = core_h * max(0.012, stroke_level)
        else:
            stroke_px = min(core_h * 0.26, core_h * 0.048 * max(0.68, stroke_level))
    else:
        if 0.0 < stroke_level <= 0.2:
            stroke_px = core_h * stroke_level
        else:
            stroke_px = min(core_h * 0.24, core_h * 0.040 * min(stroke_level, 5.0))

    font_extra = max(0.0, weight - 1.0) * core_h * 0.022 if style["glyph"] in {"sans", "serif", "slab"} else 0.0
    pad = max(3, int(math.ceil(stroke_px + font_extra + 4.0)))
    mat_w = core_w + pad * 2
    mat_h = core_h + pad * 2
    scale = _quality_scale(quality)
    mask_ss = Image.new("L", (mat_w * scale, mat_h * scale), 0)
    body_ss = (pad * scale, pad * scale, core_w * scale, core_h * scale)
    glyph = style["glyph"]
    if glyph in {"sans", "serif", "slab"}:
        boxes = _draw_font_text(
            mask_ss,
            glyph=glyph,
            text=text,
            body=body_ss,
            weight=weight,
            tracking=tracking,
            scale=scale,
        )
    else:
        boxes = _draw_custom_text(
            mask_ss,
            glyph=glyph,
            text=text,
            body=body_ss,
            weight=weight,
            tracking=tracking,
            scale=scale,
        )

    if scale > 1:
        coverage_image = mask_ss.resize((mat_w, mat_h), Image.Resampling.LANCZOS)
    else:
        coverage_image = mask_ss
    geom_cov = np.asarray(coverage_image, dtype=np.float32) / 255.0
    geom_bool = geom_cov >= 0.5
    if not np.any(geom_bool):
        return transparent

    stroke_core_cov: np.ndarray | None = None
    if fill == "outline":
        inner_dist = _distance_transform(geom_bool)
        ring_width = max(1.0, stroke_px)
        outer_cov = geom_cov * np.clip(ring_width + 0.5 - inner_dist, 0.0, 1.0)
        outer_cov = np.asarray(outer_cov, dtype=np.float32)
        outer_bool = outer_cov >= 0.02
        core_cov = outer_cov
    elif stroke_px >= 0.5:
        background = ~geom_bool
        bg_dist = _distance_transform(background)
        expanded = np.clip(stroke_px + 0.5 - bg_dist, 0.0, 1.0)
        outer_cov = np.maximum(geom_cov, expanded).astype(np.float32)
        outer_bool = outer_cov >= 0.02
        core_cov = geom_cov
        stroke_core_cov = geom_cov
    else:
        outer_cov = geom_cov
        outer_bool = geom_bool
        core_cov = geom_cov

    if not np.any(outer_bool):
        return transparent

    mat_x = core_left - pad
    mat_y = core_top - pad
    shadow = _shadow_parameters(style, core_h)
    glow = _glow_parameters(style, core_h)

    cover_specs = [(mat_x, mat_y, mat_x + mat_w, mat_y + mat_h)]
    shadow_spec: dict[str, Any] | None = None
    if shadow:
        shadow_pad = 0 if shadow["hard"] else int(math.ceil(3.0 * shadow["sigma"] + 1.0))
        sx = mat_x + int(round(shadow["dx"])) - shadow_pad
        sy = mat_y + int(round(shadow["dy"])) - shadow_pad
        sw = mat_w + shadow_pad * 2
        sh = mat_h + shadow_pad * 2
        shadow_spec = {**shadow, "pad": shadow_pad, "x": sx, "y": sy, "w": sw, "h": sh}
        cover_specs.append((sx, sy, sx + sw, sy + sh))

    glow_spec: dict[str, Any] | None = None
    if glow:
        glow_pad = int(math.ceil(3.0 * glow["sigma"] + 1.0))
        gx = mat_x - glow_pad
        gy = mat_y - glow_pad
        gw = mat_w + glow_pad * 2
        gh = mat_h + glow_pad * 2
        glow_spec = {**glow, "pad": glow_pad, "x": gx, "y": gy, "w": gw, "h": gh}
        cover_specs.append((gx, gy, gx + gw, gy + gh))

    roi_x = max(0, min(spec[0] for spec in cover_specs) - 1)
    roi_y = max(0, min(spec[1] for spec in cover_specs) - 1)
    roi_r = min(canvas_w, max(spec[2] for spec in cover_specs) + 1)
    roi_b = min(canvas_h, max(spec[3] for spec in cover_specs) + 1)
    if roi_r <= roi_x or roi_b <= roi_y:
        return transparent
    work = np.zeros((roi_b - roi_y, roi_r - roi_x, 4), dtype=np.uint8)

    if shadow and shadow_spec:
        if shadow["hard"]:
            alpha = np.clip(outer_cov * shadow["opacity"], 0.0, 1.0)
            _composite_constant_alpha(
                work,
                roi_x=roi_x,
                roi_y=roi_y,
                pos_x=int(round(mat_x + shadow["dx"])),
                pos_y=int(round(mat_y + shadow["dy"])),
                alpha=alpha,
                color=shadow["color"],
            )
        else:
            pad_s = shadow_spec["pad"]
            padded = np.zeros((mat_h + 2 * pad_s, mat_w + 2 * pad_s), dtype=np.float32)
            padded[pad_s : pad_s + mat_h, pad_s : pad_s + mat_w] = outer_cov
            blurred = _gaussian_blur(padded, shadow["sigma"])
            alpha = np.clip(blurred * shadow["opacity"], 0.0, 1.0)
            _composite_constant_alpha(
                work,
                roi_x=roi_x,
                roi_y=roi_y,
                pos_x=shadow_spec["x"],
                pos_y=shadow_spec["y"],
                alpha=alpha,
                color=shadow["color"],
            )

    if glow and glow_spec:
        pad_g = glow_spec["pad"]
        padded = np.zeros((mat_h + 2 * pad_g, mat_w + 2 * pad_g), dtype=np.float32)
        padded[pad_g : pad_g + mat_h, pad_g : pad_g + mat_w] = outer_cov
        blurred = _gaussian_blur(padded, glow["sigma"])
        alpha = 1.0 - np.exp(-blurred * glow["level"] * 1.45)
        alpha = np.clip(alpha, 0.0, 0.88)
        _composite_constant_alpha(
            work,
            roi_x=roi_x,
            roi_y=roi_y,
            pos_x=glow_spec["x"],
            pos_y=glow_spec["y"],
            alpha=alpha,
            color=glow["color"],
        )

    material = _render_material(
        style=style,
        text=text,
        boxes=boxes,
        outer_cov=outer_cov,
        core_cov=core_cov,
        outer_bool=outer_bool,
        stroke_core_cov=stroke_core_cov,
        mat_x=mat_x,
        mat_y=mat_y,
        core_rect=(core_left, core_top, core_w, core_h),
        pad=pad,
    )
    _composite_rgba(
        work,
        roi_x=roi_x,
        roi_y=roi_y,
        pos_x=mat_x,
        pos_y=mat_y,
        source=material,
    )

    if opacity < 0.999:
        work[..., 3] = np.rint(work[..., 3].astype(np.float32) * opacity).astype(np.uint8)
    work[work[..., 3] == 0, :3] = 0
    transparent.paste(Image.fromarray(work, "RGBA"), (roi_x, roi_y))
    return transparent


class _MaskProbe:
    """Callable normalized-coordinate sampler returned by ``make_mask_probe``."""

    def __init__(
        self,
        alpha: np.ndarray,
        bounds: tuple[float, float, float, float] | None,
        threshold: float = 0.02,
    ):
        self.alpha = alpha
        self.mask = alpha
        self.height, self.width = alpha.shape
        self.bounds = bounds
        self.threshold = threshold

    def __call__(self, x: float, y: float) -> float:
        nx = _as_float(x, -1.0)
        ny = _as_float(y, -1.0)
        if nx < 0.0 or nx > 1.0 or ny < 0.0 or ny > 1.0:
            return 0.0
        px = min(self.width - 1, max(0, int(round(nx * (self.width - 1)))))
        py = min(self.height - 1, max(0, int(round(ny * (self.height - 1)))))
        value = float(self.alpha[py, px]) / 255.0
        return value if value >= self.threshold else 0.0

    def at(self, x: float, y: float) -> float:
        return self(x, y)


def make_mask_probe(
    year: Mapping[str, Any] | None,
    *,
    width: int = 768,
    height: int | None = None,
    threshold: float = 0.02,
) -> _MaskProbe:
    """Build a lightweight normalized-coordinate probe for layout avoidance.

    The probe excludes shadow and glow so layout avoids the visible strokes,
    not their atmospheric falloff. Returned values are in ``[0, 1]``.
    """

    probe_w, probe_h = _resolve_output_size(width, height if height is not None else width)
    dummy = np.zeros((1, 1), dtype=np.uint8)
    if not isinstance(year, Mapping):
        return _MaskProbe(dummy, None, threshold)
    plain = dict(year)
    plain["opacity"] = 1.0
    raw_style = year.get("style")
    style = dict(raw_style) if isinstance(raw_style, Mapping) else {}
    style["shadow"] = 0.0
    style["glow"] = 0.0
    style["opacity"] = 1.0
    plain["style"] = style
    layer = render_year_layer(probe_w, probe_h, plain, quality="fast")
    alpha = np.asarray(layer.getchannel("A"), dtype=np.uint8)
    ys, xs = np.nonzero(alpha >= int(round(threshold * 255.0)))
    if xs.size == 0 or ys.size == 0:
        return _MaskProbe(alpha, None, threshold)
    bounds = (
        float(xs.min()) / max(1, probe_w - 1),
        float(ys.min()) / max(1, probe_h - 1),
        float(xs.max() + 1) / max(1, probe_w - 1),
        float(ys.max() + 1) / max(1, probe_h - 1),
    )
    return _MaskProbe(alpha, bounds, threshold)


__all__ = [
    "render_year_layer",
    "make_mask_probe",
    "get_style_presets",
    "STYLE_PRESETS",
    "GLYPHS",
]

