from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


MaskProbe = Callable[[float, float], Any]


@dataclass(frozen=True)
class _Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def center_x(self) -> float:
        return self.x + self.w * 0.5


@dataclass
class _Cell:
    rect: _Rect
    zone: str


@dataclass
class _Slot:
    zone_index: int
    column_index: int
    capacity: int
    center_x: float
    order_y: float


@dataclass
class _Zone:
    rect: _Rect
    name: str
    count: int
    columns: int
    groups: list[list[dict[str, Any]]]


class _EstimatedYearProbe:
    """Conservative raster estimate used when no real mask probe is supplied."""

    _SEGMENTS = {
        "0": "ab cdef".replace(" ", ""),
        "1": "bc",
        "2": "abged",
        "3": "abgcd",
        "4": "fgbc",
        "5": "afgcd",
        "6": "afgecd",
        "7": "abc",
        "8": "abcdefg",
        "9": "abfgcd",
    }

    def __init__(self, year: dict[str, Any] | None):
        year = year or {}
        self.x = _float(year.get("x"), 0.5)
        self.y = _float(year.get("y"), 0.5)
        half_w = max(0.0, _float(year.get("width"), 0.84)) * 0.5
        half_h = max(0.0, _float(year.get("height"), 0.22)) * 0.5
        self.x0 = max(0.0, min(1.0, self.x - half_w))
        self.x1 = max(0.0, min(1.0, self.x + half_w))
        self.y0 = max(0.0, min(1.0, self.y - half_h))
        self.y1 = max(0.0, min(1.0, self.y + half_h))
        self.bounds = (self.x0, self.y0, self.x1, self.y1)
        self.text = str(year.get("text", "2026") or "")
        style = year.get("style") if isinstance(year.get("style"), dict) else {}
        glyph = str(style.get("glyph") or _glyph_from_style_id(year.get("styleId"))).lower()
        if glyph not in {"square", "rounded", "sans", "serif", "slab", "seven"}:
            glyph = "square"
        self.glyph = glyph
        self.tracking = _float(style.get("tracking"), 0.0)
        self.weight = _float(style.get("weight"), 1.0)
        self.mask: np.ndarray | None = None
        self.mask_w = 0
        self.mask_h = 0
        if self.text and self.x1 > self.x0 and self.y1 > self.y0:
            self._build_mask()

    def __call__(self, x: float, y: float) -> bool:
        if self.mask is None or not (self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1):
            return False
        u = (x - self.x0) / (self.x1 - self.x0)
        v = (y - self.y0) / (self.y1 - self.y0)
        ix = min(self.mask_w - 1, max(0, int(u * self.mask_w)))
        iy = min(self.mask_h - 1, max(0, int(v * self.mask_h)))
        return bool(self.mask[iy, ix])

    def _build_mask(self) -> None:
        box_aspect = ((self.x1 - self.x0) / (self.y1 - self.y0))
        self.mask_h = 256
        self.mask_w = int(max(64, min(1024, round(self.mask_h * box_aspect))))
        if self.glyph in {"square", "seven"} and all(ch in self._SEGMENTS for ch in self.text):
            image = self._draw_segment_text()
            blur_size = 3
        else:
            image = self._draw_font_text()
            blur_size = {
                "sans": 5,
                "rounded": 7,
                "serif": 9,
                "slab": 7,
            }.get(self.glyph, 3)
        expanded_weight = max(0.0, self.weight - 1.0) * 2.0
        blur_size += int(round(expanded_weight))
        if blur_size > 1:
            image = image.filter(ImageFilter.MaxFilter(blur_size))
        self.mask = np.asarray(image, dtype=np.uint8) >= 64

    def _draw_segment_text(self) -> Image.Image:
        image = Image.new("L", (self.mask_w, self.mask_h), 0)
        draw = ImageDraw.Draw(image)
        count = len(self.text)
        slot_width = self.mask_w / count
        tracking_px = self.tracking * slot_width * 0.08
        inset_x = max(1.0, slot_width * (0.025 if self.glyph == "square" else 0.035))
        inset_y = self.mask_h * (0.008 if self.glyph == "square" else 0.015)
        thickness_x = max(2.0, slot_width * (0.23 if self.glyph == "square" else 0.18))
        thickness_y = max(2.0, self.mask_h * (0.21 if self.glyph == "square" else 0.17))

        for index, char in enumerate(self.text):
            left = index * slot_width + inset_x - tracking_px * 0.5
            right = (index + 1) * slot_width - inset_x + tracking_px * 0.5
            top = inset_y
            bottom = self.mask_h - inset_y
            middle = (top + bottom) * 0.5
            segments = self._SEGMENTS[char]
            if self.glyph == "square" and char == "1":
                stem_left = left + (right - left) * 0.30
                stem_right = right - (right - left) * 0.30
                draw.rectangle((stem_left, top, stem_right, bottom), fill=255)
                draw.rectangle((left, top, right, top + thickness_y), fill=255)
                continue
            half_y = thickness_y * 0.5
            if "a" in segments:
                draw.rectangle((left, top, right, top + thickness_y), fill=255)
            if "g" in segments:
                draw.rectangle(
                    (left, middle - half_y, right, middle + half_y), fill=255
                )
            if "d" in segments:
                draw.rectangle((left, bottom - thickness_y, right, bottom), fill=255)
            upper_top = top + thickness_y * 0.6
            upper_bottom = middle + half_y
            lower_top = middle - half_y
            lower_bottom = bottom - thickness_y * 0.6
            if "f" in segments:
                draw.rectangle((left, upper_top, left + thickness_x, upper_bottom), fill=255)
            if "b" in segments:
                draw.rectangle((right - thickness_x, upper_top, right, upper_bottom), fill=255)
            if "e" in segments:
                draw.rectangle((left, lower_top, left + thickness_x, lower_bottom), fill=255)
            if "c" in segments:
                draw.rectangle((right - thickness_x, lower_top, right, lower_bottom), fill=255)
        return image

    def _draw_font_text(self) -> Image.Image:
        font_files = {
            "rounded": "Fredoka.ttf",
            "sans": "ArchivoBlack-Regular.ttf",
            "serif": "PlayfairDisplay.ttf",
            "slab": "AlfaSlabOne-Regular.ttf",
        }
        filename = font_files.get(self.glyph, "ArchivoBlack-Regular.ttf")
        font_path = Path(__file__).resolve().parents[2] / "resources" / "fonts" / filename
        try:
            font = ImageFont.truetype(str(font_path), 220)
            tracking_px = self.tracking * 22.0
            widths = [float(font.getlength(char)) for char in self.text]
            margin = 80
            canvas_w = int(math.ceil(sum(widths) + tracking_px * (len(self.text) - 1) + margin * 2))
            canvas_h = 420
            canvas = Image.new("L", (max(1, canvas_w), canvas_h), 0)
            draw = ImageDraw.Draw(canvas)
            cursor = margin
            for index, char in enumerate(self.text):
                draw.text((cursor, 310), char, font=font, fill=255, anchor="ls")
                cursor += widths[index] + tracking_px
            bbox = canvas.getbbox()
            if bbox is None:
                raise ValueError("Empty font mask")
            cropped = canvas.crop(bbox)
            return cropped.resize((self.mask_w, self.mask_h), Image.Resampling.LANCZOS)
        except Exception:
            # A missing font should still yield a usable conservative mask.
            return self._draw_fallback_block()

    def _draw_fallback_block(self) -> Image.Image:
        old_glyph = self.glyph
        self.glyph = "square"
        try:
            return self._draw_segment_text()
        finally:
            self.glyph = old_glyph


def arrange(
    photos: Sequence[dict[str, Any]],
    canvas: dict[str, Any] | Sequence[float] | None,
    year: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Arrange every photo exactly once inside the selected layout regions.

    Args:
        photos: Photo dictionaries; only ``id`` and a positive aspect are required.
        canvas: ``{"width": int, "height": int}`` or a two-item ``(width, height)`` pair.
        year: Year box/style metadata used for avoidance and mask estimation.
        options: Layout mode, colour ordering and reproducibility controls.

    When ``avoidYear`` is true, the horizontal band occupied by the year box is
    reserved exclusively for the year. Photos tile the regions above and below
    it, so no photo rectangle intersects the year artwork. With ``avoidYear``
    disabled, photos tile the complete canvas and the year is overlaid.
    """

    opts = dict(options or {})
    mode = str(opts.get("mode", "mosaic")).lower()
    if mode not in {"mosaic", "rows"}:
        mode = "mosaic"
    avoid_year = bool(opts.get("avoidYear", True))
    color_order = str(opts.get("colorOrder", "warm-cool")).lower()
    reverse = bool(opts.get("reverse", False))
    seed = _int(opts.get("seed"), 2026)
    variant = _int(opts.get("variant"), 0)
    canvas_aspect = _canvas_aspect(canvas)

    valid_photos = list(photos)
    ordered = _order_photos(
        valid_photos,
        color_order=color_order,
        reverse=reverse,
        seed=seed,
    )
    if not ordered:
        return {
            "placements": [],
            "metrics": {
                "avgCrop": 0.0,
                "averageCrop": 0.0,
                "maxCrop": 0.0,
                "fullyHidden": 0,
                "hiddenCount": 0,
                "visibleCount": 0,
                "visibleRatio": 0.0,
                "photoCount": 0,
                "placementCount": 0,
                "avgVisible": 0.0,
                "score": 100.0,
                "mode": mode,
                "seed": seed,
                "variant": variant,
            },
        }

    year_data = year if isinstance(year, dict) else {}
    supplied_probe = opts.get("mask_probe")
    probe: MaskProbe | None
    if avoid_year:
        probe = supplied_probe if callable(supplied_probe) else _EstimatedYearProbe(year_data)
    else:
        probe = None

    if mode == "rows":
        cells = _build_rows(
            ordered,
            canvas_aspect=canvas_aspect,
            year=year_data,
            avoid_year=avoid_year,
            probe=probe,
            variant=variant,
            seed=seed,
        )
    else:
        cells = _build_mosaic(
            ordered,
            canvas_aspect=canvas_aspect,
            year=year_data,
            avoid_year=avoid_year,
            probe=probe,
            variant=variant,
            seed=seed,
        )

    placements: list[dict[str, Any]] = []
    crop_values: list[float] = []
    visibility_values: list[float] = []
    for photo, cell in cells:
        source_aspect = _photo_aspect(photo)
        cell_aspect = cell.rect.w * canvas_aspect / max(cell.rect.h, 1e-12)
        crop_loss = 1.0 - min(source_aspect / cell_aspect, cell_aspect / source_aspect)
        crop_loss = float(max(0.0, min(1.0, crop_loss)))
        visible = _measure_visible(probe, cell.rect) if probe is not None else 1.0
        placements.append(
            {
                "photoId": str(photo.get("id", "")),
                "x": float(cell.rect.x),
                "y": float(cell.rect.y),
                "w": float(cell.rect.w),
                "h": float(cell.rect.h),
                "zone": cell.zone,
                "locked": False,
                "crop": {"zoom": 1.0, "x": 0.5, "y": 0.5},
                "visible": float(visible),
            }
        )
        crop_values.append(crop_loss)
        visibility_values.append(visible)

    fully_hidden = sum(1 for value in visibility_values if value <= 1e-9)
    hidden_count = sum(1 for value in visibility_values if value < 0.16)
    avg_crop = float(sum(crop_values) / len(crop_values))
    max_crop = float(max(crop_values))
    avg_visible = float(sum(visibility_values) / len(visibility_values))
    score = float(max(0.0, min(100.0, 100.0 - avg_crop * 72.0 - max_crop * 18.0 - hidden_count * 7.0)))
    metrics = {
        "avgCrop": avg_crop,
        "averageCrop": avg_crop,
        "maxCrop": max_crop,
        "fullyHidden": int(fully_hidden),
        "hiddenCount": int(hidden_count),
        "visibleCount": int(len(visibility_values) - fully_hidden),
        "visibleRatio": avg_visible,
        "photoCount": len(ordered),
        "placementCount": len(placements),
        "avgVisible": avg_visible,
        "minVisible": float(min(visibility_values)),
        "totalVisible": float(sum(visibility_values)),
        "score": score,
        "mode": mode,
        "avoidYear": avoid_year,
        "colorOrder": color_order,
        "reverse": reverse,
        "seed": seed,
        "variant": variant,
    }
    return {"placements": placements, "metrics": metrics}


def _build_mosaic(
    ordered: list[dict[str, Any]],
    *,
    canvas_aspect: float,
    year: dict[str, Any],
    avoid_year: bool,
    probe: MaskProbe | None,
    variant: int,
    seed: int,
) -> list[tuple[dict[str, Any], _Cell]]:
    count = len(ordered)
    if count == 1:
        return [(ordered[0], _Cell(_Rect(0.0, 0.0, 1.0, 1.0), "full"))]

    year_x0 = max(0.0, min(1.0, _float(year.get("x"), 0.5) - _float(year.get("width"), 0.84) * 0.5))
    year_x1 = max(0.0, min(1.0, _float(year.get("x"), 0.5) + _float(year.get("width"), 0.84) * 0.5))
    year_y0 = max(0.0, min(1.0, _float(year.get("y"), 0.5) - _float(year.get("height"), 0.22) * 0.5))
    year_y1 = max(0.0, min(1.0, _float(year.get("y"), 0.5) + _float(year.get("height"), 0.22) * 0.5))

    if avoid_year and probe is not None:
        if count == 2:
            return _build_full_height_visibility_columns(
                ordered, probe=probe, canvas_aspect=canvas_aspect
            )
        band_height = year_y1 - year_y0
        if count <= 5 and year_y0 >= 0.08 and year_y1 <= 0.92:
            top_count = max(1, min(count - 1, int(round(count * 0.5))))
            zones = [
                _make_zone("top", _Rect(0.0, 0.0, 1.0, 0.5), top_count),
                _make_zone("bottom", _Rect(0.0, 0.5, 1.0, 0.5), count - top_count),
            ]
            for zone in zones:
                zone.columns = _choose_column_count(
                    zone.count, zone.rect, canvas_aspect, ordered, variant
                )
            return _allocate_and_build_columns(zones, ordered, canvas_aspect)
        if band_height <= 1e-6 or year_y0 <= 1e-6 or year_y1 >= 1.0 - 1e-6:
            return _build_full_height_columns(
                ordered,
                canvas_aspect=canvas_aspect,
                probe=probe,
                variant=variant,
            )
        return _build_avoiding_mosaic(
            ordered,
            canvas_aspect=canvas_aspect,
            band=(year_y0, year_y1),
            probe=probe,
            variant=variant,
        )

    split = 0.5
    top_count = max(1, min(count - 1, int(round(count * split))))
    bottom_count = count - top_count
    zones = [
        _make_zone("top", _Rect(0.0, 0.0, 1.0, split), top_count),
        _make_zone("bottom", _Rect(0.0, split, 1.0, 1.0 - split), bottom_count),
    ]
    for zone in zones:
        zone.columns = _choose_column_count(
            zone.count, zone.rect, canvas_aspect, ordered, variant
        )
    return _allocate_and_build_columns(zones, ordered, canvas_aspect)


def _zone_counts_around_band(
    count: int,
    band: tuple[float, float],
    *,
    minimum_height: float = 0.035,
) -> tuple[int, int] | None:
    """Split photos between the usable areas above and below a reserved band."""
    if count <= 0:
        return (0, 0)
    band_y0, band_y1 = band
    top_height = max(0.0, min(1.0, band_y0))
    bottom_height = max(0.0, min(1.0, 1.0 - band_y1))
    top_usable = top_height >= minimum_height
    bottom_usable = bottom_height >= minimum_height
    if not top_usable and not bottom_usable:
        return None
    if count == 1:
        if top_usable and bottom_usable:
            return (1, 0) if top_height >= bottom_height else (0, 1)
        return (1, 0) if top_usable else (0, 1)
    if top_usable and not bottom_usable:
        return (count, 0)
    if bottom_usable and not top_usable:
        return (0, count)

    top_count = int(round(count * top_height / max(top_height + bottom_height, 1e-9)))
    top_count = max(1, min(count - 1, top_count))
    return (top_count, count - top_count)


def _avoidance_band(
    year: dict[str, Any] | None,
    probe: MaskProbe | None,
    *,
    clearance: float = 0.003,
) -> tuple[float, float]:
    """Return a vertical band that covers the actual rendered glyph bounds."""
    bounds = getattr(probe, "bounds", None)
    if (
        isinstance(bounds, (tuple, list))
        and len(bounds) == 4
        and all(isinstance(value, (int, float)) for value in bounds)
    ):
        y0 = max(0.0, float(bounds[1]) - clearance)
        y1 = min(1.0, float(bounds[3]) + clearance)
        if y1 - y0 > 1e-6:
            return y0, y1
    year = year or {}
    y0 = max(
        0.0,
        min(
            1.0,
            _float(year.get("y"), 0.5)
            - _float(year.get("height"), 0.22) * 0.5
            - clearance,
        ),
    )
    y1 = max(
        0.0,
        min(
            1.0,
            _float(year.get("y"), 0.5)
            + _float(year.get("height"), 0.22) * 0.5
            + clearance,
        ),
    )
    return y0, y1


def _rect_is_clear(
    probe: MaskProbe,
    rect: _Rect,
    samples_x: int = 5,
    samples_y: int = 5,
) -> bool:
    for ix in range(samples_x):
        x = rect.x + (ix + 0.5) * rect.w / samples_x
        for iy in range(samples_y):
            y = rect.y + (iy + 0.5) * rect.h / samples_y
            if _is_hidden(probe, x, y):
                return False
    return True


def _mask_windows_in_band(
    probe: MaskProbe,
    band: tuple[float, float],
) -> list[_Rect]:
    """Find disjoint rectangular photo windows in the free space around glyphs.

    The glyph band is sampled once on a modest grid. Columns are grouped by
    identical vertical free runs and consecutive columns are merged into
    rectangles. This naturally captures digit counters (0, 6, 8, 9), open
    shelves (2), gaps between digits and the outer margins, while never
    crossing a painted stroke.
    """
    band_y0, band_y1 = band
    band_height = band_y1 - band_y0
    if band_height <= 1e-6:
        return []
    nx = 64
    ny = max(18, min(36, int(round(band_height * 128))))
    dx = 1.0 / nx
    dy = band_height / ny

    def cell_clear(ix: int, iy: int) -> bool:
        for fx in (0.15, 0.5, 0.85):
            x = (ix + fx) * dx
            for fy in (0.15, 0.5, 0.85):
                y = band_y0 + (iy + fy) * dy
                if _is_hidden(probe, x, y):
                    return False
        return True

    opened: dict[tuple[int, int], int] = {}
    raw_rects: list[_Rect] = []
    for ix in range(nx):
        visible = [cell_clear(ix, iy) for iy in range(ny)]
        runs: set[tuple[int, int]] = set()
        start: int | None = None
        for iy, value in enumerate(visible + [False]):
            if value and start is None:
                start = iy
            elif not value and start is not None:
                runs.add((start, iy))
                start = None
        for run in list(opened):
            if run not in runs:
                run_start = opened.pop(run)
                raw_rects.append(
                    _Rect(
                        run_start * dx,
                        band_y0 + run[0] * dy,
                        (ix - run_start) * dx,
                        (run[1] - run[0]) * dy,
                    )
                )
        for run in runs:
            if run not in opened:
                opened[run] = ix
    for run, run_start in opened.items():
        raw_rects.append(
            _Rect(
                run_start * dx,
                band_y0 + run[0] * dy,
                (nx - run_start) * dx,
                (run[1] - run[0]) * dy,
            )
        )

    # A slim breathing margin keeps bevels and font antialiasing clear of photos.
    pad = 0.0022
    windows: list[_Rect] = []
    for rect in raw_rects:
        inset = _Rect(
            rect.x + pad,
            rect.y + pad,
            rect.w - pad * 2,
            rect.h - pad * 2,
        )
        if inset.w < 0.012 or inset.h < 0.012 or inset.w * inset.h < 0.0018:
            continue
        if _rect_is_clear(probe, inset, 5, 5):
            windows.append(inset)
    return windows


def _select_center_windows(
    windows: list[_Rect],
    ordered: list[dict[str, Any]],
    canvas_aspect: float,
) -> list[_Rect]:
    count = len(ordered)
    if not windows or count < 3:
        return []
    # Keep at least two photos for the upper/lower wall and prevent the year
    # band from consuming an oversized share when only a few photos exist.
    max_center = min(len(windows), count - 2)
    if count >= 5:
        max_center = min(max_center, max(1, int(round(count * 0.22))))
    if max_center <= 0:
        return []
    average_aspect = sum(_photo_aspect(photo) for photo in ordered) / count
    scored: list[tuple[float, _Rect]] = []
    for rect in windows:
        box_aspect = rect.w * canvas_aspect / max(rect.h, 1e-9)
        crop_loss = 1.0 - min(
            average_aspect / max(box_aspect, 1e-9),
            box_aspect / max(average_aspect, 1e-9),
        )
        score = rect.w * rect.h * (1.0 - 0.5 * max(0.0, crop_loss))
        scored.append((score, rect))
    scored.sort(key=lambda item: (item[0], -item[1].x, -item[1].y), reverse=True)
    selected = [rect for _, rect in scored[:max_center]]
    selected.sort(key=lambda rect: (rect.x, rect.y))
    return selected


def _build_avoiding_mosaic(
    ordered: list[dict[str, Any]],
    *,
    canvas_aspect: float,
    band: tuple[float, float],
    probe: MaskProbe,
    variant: int,
) -> list[tuple[dict[str, Any], _Cell]]:
    band_y0, band_y1 = band
    count = len(ordered)
    nx = 128
    ny = 14
    visible_grid, visible_fraction = _visibility_grid(probe, 0.0, 1.0, band_y0, band_y1, nx, ny)
    visible_bins = int(np.count_nonzero(np.any(visible_grid, axis=1)))
    if visible_bins == 0 or visible_fraction < 0.005:
        return _build_full_height_columns(
            ordered,
            canvas_aspect=canvas_aspect,
            probe=probe,
            variant=variant,
        )

    top_height = band_y0
    bottom_height = 1.0 - band_y1
    average_aspect = sum(_photo_aspect(photo) for photo in ordered) / count
    ideal_centre = canvas_aspect / max((band_y1 - band_y0) * average_aspect, 1e-6)
    centre_cap = max(1, min(12, count // 3, visible_bins // 3))
    centre_count = max(1, min(count - 2, centre_cap, int(round(ideal_centre))))
    side_counts = _allocate_counts(
        count - centre_count, [top_height, bottom_height], minimum=0
    )
    counts = [side_counts[0], centre_count, side_counts[1]]

    top_zone = _make_zone("top", _Rect(0.0, 0.0, 1.0, band_y0), counts[0])
    bottom_zone = _make_zone(
        "bottom", _Rect(0.0, band_y1, 1.0, 1.0 - band_y1), counts[2]
    )
    top_zone.columns = _choose_column_count(
        top_zone.count, top_zone.rect, canvas_aspect, ordered, variant
    )
    bottom_zone.columns = _choose_column_count(
        bottom_zone.count, bottom_zone.rect, canvas_aspect, ordered, variant
    )

    centre_count = counts[1]
    centre_boundaries = _visibility_partition(
        probe, 0.0, 1.0, band_y0, band_y1, centre_count
    )
    slots: list[_Slot] = []
    zones = [top_zone, bottom_zone]
    for zone_index, zone in enumerate(zones):
        capacities = _balanced_group_sizes(zone.count, zone.columns)
        zone.groups = []
        for column_index, capacity in enumerate(capacities):
            center_x = zone.rect.x + zone.rect.w * (column_index + 0.5) / zone.columns
            slots.append(_Slot(zone_index, column_index, capacity, center_x, zone.rect.y))
    for index in range(centre_count):
        left, right = centre_boundaries[index], centre_boundaries[index + 1]
        slots.append(_Slot(2, index, 1, (left + right) * 0.5, band_y0))

    ordered_slots = sorted(slots, key=lambda slot: (slot.center_x, slot.order_y, slot.column_index))
    cursor = 0
    assignment: dict[int, list[dict[str, Any]]] = {}
    for slot in ordered_slots:
        assignment[(slot.zone_index, slot.column_index)] = ordered[cursor : cursor + slot.capacity]
        cursor += slot.capacity

    for zone_index, zone in enumerate(zones):
        initial_groups = [
            assignment[(zone_index, column_index)]
            for column_index in range(zone.columns)
        ]
        zone.groups = _rebalance_zone_groups(initial_groups)
    centre_aspects = [
        _photo_aspect(assignment[(2, index)][0]) for index in range(centre_count)
    ]
    centre_boundaries = _visibility_partition(
        probe, 0.0, 1.0, band_y0, band_y1, centre_count, weights=centre_aspects
    )

    results: list[tuple[dict[str, Any], _Cell]] = []
    for zone_index, zone in enumerate(zones):
        results.extend(_columns_to_cells(zone, canvas_aspect))

    # Centre columns each contain one photo because the slot capacities are all one.
    for index in range(centre_count):
        photo = assignment[(2, index)][0]
        left, right = centre_boundaries[index], centre_boundaries[index + 1]
        results.append(
            (
                photo,
                _Cell(_Rect(left, band_y0, right - left, band_y1 - band_y0), "center"),
            )
        )
    return results


def _build_full_height_columns(
    ordered: list[dict[str, Any]],
    *,
    canvas_aspect: float,
    probe: MaskProbe,
    variant: int,
) -> list[tuple[dict[str, Any], _Cell]]:
    zone = _make_zone("full", _Rect(0.0, 0.0, 1.0, 1.0), len(ordered))
    zone.columns = _choose_column_count(
        zone.count, zone.rect, canvas_aspect, ordered, variant
    )
    capacities = _balanced_group_sizes(zone.count, zone.columns)
    zone.groups = []
    cursor = 0
    for capacity in capacities:
        group = ordered[cursor : cursor + capacity]
        cursor += capacity
        zone.groups.append(group)
    return _columns_to_cells(zone, canvas_aspect)


def _build_full_height_visibility_columns(
    ordered: list[dict[str, Any]],
    *,
    probe: MaskProbe,
    canvas_aspect: float,
) -> list[tuple[dict[str, Any], _Cell]]:
    count = len(ordered)
    boundaries = _visibility_partition(probe, 0.0, 1.0, 0.0, 1.0, count)
    cells: list[tuple[dict[str, Any], _Cell]] = []
    for index, photo in enumerate(ordered):
        left, right = boundaries[index], boundaries[index + 1]
        cells.append(
            (photo, _Cell(_Rect(left, 0.0, right - left, 1.0), "full"))
        )
    return cells


def _make_zone(name: str, rect: _Rect, count: int) -> _Zone:
    return _Zone(rect=rect, name=name, count=count, columns=1, groups=[])


def _allocate_and_build_columns(
    zones: list[_Zone],
    ordered: list[dict[str, Any]],
    canvas_aspect: float,
) -> list[tuple[dict[str, Any], _Cell]]:
    slots: list[_Slot] = []
    for zone_index, zone in enumerate(zones):
        capacities = _balanced_group_sizes(zone.count, zone.columns)
        for column_index, capacity in enumerate(capacities):
            center_x = zone.rect.x + zone.rect.w * (column_index + 0.5) / zone.columns
            slots.append(
                _Slot(
                    zone_index,
                    column_index,
                    capacity,
                    center_x,
                    zone.rect.y,
                )
            )
    slots.sort(key=lambda slot: (slot.center_x, slot.order_y, slot.column_index))
    assignments: dict[tuple[int, int], list[dict[str, Any]]] = {}
    cursor = 0
    for slot in slots:
        assignments[(slot.zone_index, slot.column_index)] = ordered[
            cursor : cursor + slot.capacity
        ]
        cursor += slot.capacity
    for zone_index, zone in enumerate(zones):
        initial_groups = [
            assignments[(zone_index, column_index)] for column_index in range(zone.columns)
        ]
        zone.groups = _rebalance_zone_groups(initial_groups)
    results: list[tuple[dict[str, Any], _Cell]] = []
    for zone in zones:
        results.extend(_columns_to_cells(zone, canvas_aspect))
    return results


def _columns_to_cells(
    zone: _Zone, canvas_aspect: float
) -> list[tuple[dict[str, Any], _Cell]]:
    if not zone.groups:
        return []
    inverse_sums: list[float] = []
    for group in zone.groups:
        inverse_sum = sum(1.0 / _photo_aspect(photo) for photo in group)
        inverse_sums.append(max(inverse_sum, 1e-9))
    total_inverse = sum(inverse_sums)
    results: list[tuple[dict[str, Any], _Cell]] = []
    x_cursor = zone.rect.x
    for column_index, group in enumerate(zone.groups):
        if column_index == len(zone.groups) - 1:
            column_right = zone.rect.right
        else:
            column_right = zone.rect.x + zone.rect.w * (
                sum(inverse_sums[: column_index + 1]) / total_inverse
            )
        column_width = column_right - x_cursor
        group_inverse = [1.0 / _photo_aspect(photo) for photo in group]
        group_total = sum(group_inverse)
        y_cursor = zone.rect.y
        for photo_index, (photo, inverse_aspect) in enumerate(zip(group, group_inverse)):
            if photo_index == len(group) - 1:
                cell_bottom = zone.rect.bottom
            else:
                cell_bottom = zone.rect.y + zone.rect.h * (
                    sum(group_inverse[: photo_index + 1]) / group_total
                )
            rect = _Rect(x_cursor, y_cursor, column_width, cell_bottom - y_cursor)
            results.append((photo, _Cell(rect, zone.name)))
            y_cursor = cell_bottom
        x_cursor = column_right
    return results


def _rebalance_zone_groups(
    groups: list[list[dict[str, Any]]]
) -> list[list[dict[str, Any]]]:
    """Choose contiguous column boundaries that equalise natural column widths."""

    column_count = len(groups)
    sequence = [photo for group in groups for photo in group]
    if column_count <= 1 or len(sequence) <= column_count:
        return groups
    inverse = [1.0 / _photo_aspect(photo) for photo in sequence]
    prefix = [0.0]
    for value in inverse:
        prefix.append(prefix[-1] + value)
    target = prefix[-1] / column_count
    if target <= 1e-12:
        return groups

    inf = float("inf")
    size = len(sequence)
    costs = [[inf] * (size + 1) for _ in range(column_count + 1)]
    previous = [[-1] * (size + 1) for _ in range(column_count + 1)]
    costs[0][0] = 0.0
    for column in range(1, column_count + 1):
        for end in range(column, size - (column_count - column) + 1):
            best = inf
            best_start = -1
            for start in range(column - 1, end):
                if costs[column - 1][start] == inf:
                    continue
                column_sum = prefix[end] - prefix[start]
                log_ratio = math.log(max(column_sum, 1e-12) / target)
                total = costs[column - 1][start] + log_ratio * log_ratio
                if total < best:
                    best = total
                    best_start = start
            costs[column][end] = best
            previous[column][end] = best_start
    if not math.isfinite(costs[column_count][size]):
        return groups
    boundaries = [size]
    end = size
    for column in range(column_count, 0, -1):
        start = previous[column][end]
        if start < 0:
            return groups
        boundaries.append(start)
        end = start
    boundaries.reverse()
    return [sequence[boundaries[index] : boundaries[index + 1]] for index in range(column_count)]


def _build_rows(
    ordered: list[dict[str, Any]],
    *,
    canvas_aspect: float,
    year: dict[str, Any],
    avoid_year: bool,
    probe: MaskProbe | None,
    variant: int,
    seed: int,
) -> list[tuple[dict[str, Any], _Cell]]:
    count = len(ordered)
    if count == 1:
        return [(ordered[0], _Cell(_Rect(0.0, 0.0, 1.0, 1.0), "row"))]

    avg_aspect = math.exp(
        sum(math.log(max(0.15, min(8.0, _photo_aspect(photo)))) for photo in ordered)
        / count
    )
    base_rows = int(round(math.sqrt(count * avg_aspect / max(canvas_aspect, 1e-6))))
    offsets = (0, 1, -1, 2, -2)
    row_count = max(1, min(count, base_rows + offsets[variant % len(offsets)]))

    year_y0 = max(
        0.0,
        min(1.0, _float(year.get("y"), 0.5) - _float(year.get("height"), 0.22) * 0.5),
    )
    year_y1 = max(
        0.0,
        min(1.0, _float(year.get("y"), 0.5) + _float(year.get("height"), 0.22) * 0.5),
    )

    caps: list[int] = []
    intersects: list[bool] = []
    for row_index in range(row_count):
        y0 = row_index / row_count
        y1 = (row_index + 1) / row_count
        overlap = avoid_year and probe is not None and min(y1, year_y1) > max(y0, year_y0)
        intersects.append(overlap)
        if overlap:
            nx = max(160, min(512, count * 4))
            grid, _ = _visibility_grid(probe, 0.0, 1.0, y0, y1, nx, 14)
            visible_bins = int(np.count_nonzero(np.any(grid, axis=1)))
            caps.append(visible_bins)
        else:
            caps.append(count)

    if sum(caps) < count or any(cap < 1 for cap in caps):
        # A fully opaque horizontal slice cannot support equal rows containing
        # distinct photos. A single full-height row keeps every photo visible.
        row_count = 1
        caps = [max(count, 1)]
        intersects = [avoid_year and probe is not None]
        if intersects[0] and probe is not None:
            nx = max(256, min(2048, count * 4))
            grid, _ = _visibility_grid(probe, 0.0, 1.0, 0.0, 1.0, nx, 20)
            caps = [int(np.count_nonzero(np.any(grid, axis=1)))]

    groups = _partition_rows_dp(
        ordered,
        row_count=row_count,
        caps=caps,
        target_sum=max(canvas_aspect * row_count, 1e-6),
    )
    if groups is None:
        sizes = _balanced_group_sizes(count, row_count)
        groups = []
        cursor = 0
        for size in sizes:
            groups.append(ordered[cursor : cursor + size])
            cursor += size

    results: list[tuple[dict[str, Any], _Cell]] = []
    for row_index, group in enumerate(groups):
        y0 = row_index / row_count
        y1 = (row_index + 1) / row_count
        if avoid_year and probe is not None and intersects[row_index]:
            boundaries = _visibility_partition(
                probe,
                0.0,
                1.0,
                y0,
                y1,
                len(group),
                weights=[_photo_aspect(photo) for photo in group],
            )
            for index, photo in enumerate(group):
                left, right = boundaries[index], boundaries[index + 1]
                results.append(
                    (photo, _Cell(_Rect(left, y0, right - left, y1 - y0), "row"))
                )
        else:
            aspects = [_photo_aspect(photo) for photo in group]
            aspect_sum = sum(aspects)
            x_cursor = 0.0
            for index, (photo, aspect) in enumerate(zip(group, aspects)):
                if index == len(group) - 1:
                    right = 1.0
                else:
                    right = x_cursor + aspect / aspect_sum
                results.append(
                    (
                        photo,
                        _Cell(_Rect(x_cursor, y0, right - x_cursor, y1 - y0), "row"),
                    )
                )
                x_cursor = right
    return results


def _build_rows_reserved_band(
    ordered: list[dict[str, Any]],
    *,
    canvas_aspect: float,
    band: tuple[float, float],
    probe: MaskProbe,
    variant: int,
) -> list[tuple[dict[str, Any], _Cell]] | None:
    band_y0, band_y1 = band
    windows = _select_center_windows(
        _mask_windows_in_band(probe, band),
        ordered,
        canvas_aspect,
    )
    remaining = list(ordered)
    center_photos: list[dict[str, Any]] = []
    for window in windows:
        position = min(
            len(remaining) - 1,
            max(0, int(round(window.center_x * len(remaining) - 0.5))),
        )
        center_photos.append(remaining.pop(position))
    counts = _zone_counts_around_band(len(remaining), band)
    if counts is None:
        return None
    results: list[tuple[dict[str, Any], _Cell]] = []
    cursor = 0
    if counts[0] > 0:
        results.extend(
            _build_rows_in_rect(
                remaining[cursor : cursor + counts[0]],
                _Rect(0.0, 0.0, 1.0, band_y0),
                canvas_aspect=canvas_aspect,
                variant=variant,
                zone_name="top",
            )
        )
        cursor += counts[0]
    if counts[1] > 0:
        results.extend(
            _build_rows_in_rect(
                remaining[cursor : cursor + counts[1]],
                _Rect(0.0, band_y1, 1.0, 1.0 - band_y1),
                canvas_aspect=canvas_aspect,
                variant=variant,
                zone_name="bottom",
            )
        )
    for window, photo in zip(windows, center_photos):
        results.append((photo, _Cell(window, "middle")))
    return results


def _build_rows_in_rect(
    ordered: list[dict[str, Any]],
    rect: _Rect,
    *,
    canvas_aspect: float,
    variant: int,
    zone_name: str,
) -> list[tuple[dict[str, Any], _Cell]]:
    """Fill one horizontal region with equal-height rows."""
    count = len(ordered)
    if count == 1:
        return [(ordered[0], _Cell(rect, zone_name))]
    avg_aspect = math.exp(
        sum(math.log(max(0.15, min(8.0, _photo_aspect(photo)))) for photo in ordered)
        / count
    )
    zone_aspect = rect.w * canvas_aspect / max(rect.h, 1e-9)
    base_rows = int(round(math.sqrt(count * avg_aspect / max(zone_aspect, 1e-6))))
    offsets = (0, 1, -1, 2, -2)
    row_count = max(1, min(count, base_rows + offsets[variant % len(offsets)]))
    groups = _partition_rows_dp(
        ordered,
        row_count=row_count,
        caps=[count] * row_count,
        target_sum=max(zone_aspect * row_count, 1e-6),
    )
    if groups is None:
        sizes = _balanced_group_sizes(count, row_count)
        groups = []
        cursor = 0
        for size in sizes:
            groups.append(ordered[cursor : cursor + size])
            cursor += size

    results: list[tuple[dict[str, Any], _Cell]] = []
    row_height = rect.h / len(groups)
    for row_index, group in enumerate(groups):
        aspects = [_photo_aspect(photo) for photo in group]
        aspect_sum = max(sum(aspects), 1e-9)
        x_cursor = rect.x
        y0 = rect.y + row_index * row_height
        for index, (photo, aspect) in enumerate(zip(group, aspects)):
            if index == len(group) - 1:
                right = rect.right
            else:
                right = x_cursor + rect.w * aspect / aspect_sum
            results.append(
                (
                    photo,
                    _Cell(_Rect(x_cursor, y0, right - x_cursor, row_height), zone_name),
                )
            )
            x_cursor = right
    return results


def _partition_rows_dp(
    photos: list[dict[str, Any]],
    *,
    row_count: int,
    caps: list[int],
    target_sum: float,
) -> list[list[dict[str, Any]]] | None:
    count = len(photos)
    if row_count <= 0 or row_count > count or sum(caps) < count or any(cap <= 0 for cap in caps):
        return None
    aspects = [_photo_aspect(photo) for photo in photos]
    prefix = [0.0]
    for aspect in aspects:
        prefix.append(prefix[-1] + aspect)

    suffix_caps = [0] * (row_count + 1)
    for index in range(row_count - 1, -1, -1):
        suffix_caps[index] = suffix_caps[index + 1] + caps[index]

    inf = float("inf")
    dp = [[inf] * (count + 1) for _ in range(row_count + 1)]
    previous_start = [[-1] * (count + 1) for _ in range(row_count + 1)]
    dp[0][0] = 0.0
    average_group = max(1, int(math.ceil(count / row_count)))
    max_segment = min(count, max(8, average_group * 4 + 2))

    for row in range(1, row_count + 1):
        remaining_rows = row_count - row
        remaining_min = remaining_rows
        remaining_max = suffix_caps[row]
        row_cap = min(caps[row - 1], max_segment)
        endpoints = range(row, count + 1)
        for end in endpoints:
            remaining_count = count - end
            if remaining_count < remaining_min or remaining_count > remaining_max:
                continue
            best = inf
            best_start = -1
            start_min = max(row - 1, end - row_cap)
            start_max = end - 1
            for start in range(start_min, start_max + 1):
                if dp[row - 1][start] == inf:
                    continue
                segment_sum = prefix[end] - prefix[start]
                if segment_sum <= 1e-12:
                    continue
                ratio = segment_sum / target_sum
                log_ratio = math.log(ratio)
                cost = log_ratio * log_ratio + 0.04 * abs(log_ratio)
                total = dp[row - 1][start] + cost
                if total < best:
                    best = total
                    best_start = start
            dp[row][end] = best
            previous_start[row][end] = best_start

    if not math.isfinite(dp[row_count][count]):
        return None
    boundaries: list[int] = [count]
    end = count
    for row in range(row_count, 0, -1):
        start = previous_start[row][end]
        if start < 0:
            return None
        boundaries.append(start)
        end = start
    boundaries.reverse()
    return [photos[boundaries[index] : boundaries[index + 1]] for index in range(row_count)]


def _order_photos(
    photos: list[dict[str, Any]],
    *,
    color_order: str,
    reverse: bool,
    seed: int,
) -> list[dict[str, Any]]:
    def stable_id(photo: dict[str, Any]) -> str:
        return str(photo.get("id", ""))

    items = list(photos)
    if color_order in {"warm-cool", "warmcool", "warm_cool", "cool-warm"}:
        items.sort(
            key=lambda photo: (
                _float(photo.get("warmth"), 0.0),
                _float(photo.get("brightness"), 0.0),
                stable_id(photo),
            )
        )
        if color_order == "cool-warm":
            reverse = not reverse
    elif color_order in {"brightness", "bright"}:
        items.sort(
            key=lambda photo: (
                _float(photo.get("brightness"), 0.0),
                _float(photo.get("warmth"), 0.0),
                stable_id(photo),
            )
        )
    elif color_order in {"time", "captured", "capturedAt"}:
        items.sort(key=_time_sort_key)
    elif color_order == "cluster":
        items = _order_by_colour_clusters(items)
    elif color_order == "random":
        items.sort(key=stable_id)
        random.Random(seed).shuffle(items)
    else:
        # Manual keeps the supplied order.
        items = list(photos)

    if reverse:
        items.reverse()
    return items


def _order_by_colour_clusters(photos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(photos) <= 2:
        return sorted(
            photos,
            key=lambda photo: (
                _float(photo.get("warmth"), 0.0),
                _float(photo.get("brightness"), 0.0),
                str(photo.get("id", "")),
            ),
        )
    features = np.asarray([_colour_feature(photo) for photo in photos], dtype=np.float32)
    cluster_count = min(5, max(2, int(round(math.sqrt(len(photos) / 4.0)))))
    first = int(np.argmin(features[:, 0] * 0.4 + features[:, 1]))
    centres = [features[first]]
    while len(centres) < cluster_count:
        centre_array = np.asarray(centres, dtype=np.float32)
        distances = np.min(
            np.sum((features[:, None, :] - centre_array[None, :, :]) ** 2, axis=2), axis=1
        )
        index = int(np.argmax(distances))
        if distances[index] <= 1e-7:
            break
        centres.append(features[index])
    centre_array = np.asarray(centres, dtype=np.float32)
    labels = np.zeros(len(photos), dtype=np.int32)
    for _ in range(12):
        distances = np.sum((features[:, None, :] - centre_array[None, :, :]) ** 2, axis=2)
        new_labels = np.argmin(distances, axis=1)
        updated = centre_array.copy()
        for index in range(len(centre_array)):
            members = new_labels == index
            if np.any(members):
                updated[index] = features[members].mean(axis=0)
        if np.array_equal(new_labels, labels) and np.allclose(updated, centre_array):
            labels = new_labels
            break
        labels = new_labels
        centre_array = updated

    clusters: dict[int, list[dict[str, Any]]] = {}
    for label, photo in zip(labels.tolist(), photos):
        clusters.setdefault(label, []).append(photo)
    ordered: list[dict[str, Any]] = []
    cluster_keys = sorted(
        clusters,
        key=lambda label: (
            sum(_float(photo.get("warmth"), 0.0) for photo in clusters[label]) / len(clusters[label]),
            min(str(photo.get("id", "")) for photo in clusters[label]),
        ),
    )
    for label in cluster_keys:
        ordered.extend(
            sorted(
                clusters[label],
                key=lambda photo: (
                    _float(photo.get("warmth"), 0.0),
                    _float(photo.get("brightness"), 0.0),
                    str(photo.get("id", "")),
                ),
            )
        )
    return ordered


def _colour_feature(photo: dict[str, Any]) -> tuple[float, float, float]:
    lab = photo.get("lab")
    if isinstance(lab, (list, tuple)) and len(lab) >= 3:
        try:
            return (
                float(lab[0]) / 100.0,
                float(lab[1]) / 100.0,
                float(lab[2]) / 100.0,
            )
        except (TypeError, ValueError):
            pass
    palette = photo.get("palette")
    if isinstance(palette, (list, tuple)) and palette:
        converted = _hex_to_lab(str(palette[0]))
        if converted is not None:
            return converted
    warmth = max(-1.0, min(1.0, _float(photo.get("warmth"), 0.0)))
    brightness = max(0.0, min(1.0, _float(photo.get("brightness"), 0.5)))
    saturation = max(0.0, min(1.0, _float(photo.get("saturation"), 0.5)))
    a = warmth * 35.0 * saturation
    b = warmth * 55.0 * math.sqrt(saturation)
    return brightness, a / 100.0, b / 100.0


def _hex_to_lab(value: str) -> tuple[float, float, float] | None:
    text = value.strip().lstrip("#")
    if len(text) != 6:
        return None
    try:
        rgb = np.array([int(text[index : index + 2], 16) for index in (0, 2, 4)], dtype=np.float32)
    except ValueError:
        return None
    rgb = rgb / 255.0
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    matrix = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ],
        dtype=np.float32,
    )
    xyz = (linear @ matrix.T) / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    epsilon = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    f = np.where(xyz > epsilon, np.cbrt(xyz), (kappa * xyz + 16.0) / 116.0)
    return (
        float((116.0 * f[1] - 16.0) / 100.0),
        float(500.0 * (f[0] - f[1]) / 100.0),
        float(200.0 * (f[1] - f[2]) / 100.0),
    )


def _time_sort_key(photo: dict[str, Any]) -> tuple[int, float, str]:
    value = photo.get("capturedAt")
    if value:
        text = str(value).strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return (0, parsed.timestamp(), str(photo.get("id", "")))
        except (ValueError, OverflowError, OSError):
            pass
    return (1, 0.0, str(photo.get("path") or photo.get("name") or photo.get("id", "")))


def _choose_column_count(
    zone_photo_count: int,
    zone_rect: _Rect,
    canvas_aspect: float,
    ordered: list[dict[str, Any]],
    variant: int,
) -> int:
    if zone_photo_count <= 1:
        return max(1, zone_photo_count)
    if zone_photo_count <= 4:
        return zone_photo_count
    sample = ordered
    mean_aspect = sum(
        max(0.15, min(8.0, _photo_aspect(photo))) for photo in sample
    ) / len(sample)
    x = max(1e-6, zone_rect.x)
    width = max(1e-6, zone_rect.w)
    height = max(1e-6, zone_rect.h)
    estimate = math.sqrt(
        (width / height) * canvas_aspect * zone_photo_count / max(mean_aspect, 1e-6)
    )
    offsets = (0, 1, -1, 2, -2)
    columns = int(round(estimate)) + offsets[variant % len(offsets)]
    return max(1, min(zone_photo_count, columns))


def _balanced_group_sizes(total: int, groups: int) -> list[int]:
    groups = max(1, min(total, groups))
    base, remainder = divmod(total, groups)
    return [base + (1 if index < remainder else 0) for index in range(groups)]


def _allocate_counts(count: int, weights: Sequence[float], minimum: int) -> list[int]:
    length = len(weights)
    if length == 0:
        return []
    safe_weights = [max(0.0, float(weight)) for weight in weights]
    if sum(safe_weights) <= 1e-12:
        safe_weights = [1.0] * length
    result = [minimum] * length
    remaining = count - minimum * length
    if remaining <= 0:
        return result
    total_weight = sum(safe_weights)
    raw = [remaining * weight / total_weight for weight in safe_weights]
    floors = [int(math.floor(value)) for value in raw]
    for index in range(length):
        result[index] += floors[index]
    leftover = remaining - sum(floors)
    order = sorted(
        range(length),
        key=lambda index: (raw[index] - floors[index], safe_weights[index], -index),
        reverse=True,
    )
    for index in order[:leftover]:
        result[index] += 1
    return result


def _visibility_grid(
    probe: MaskProbe,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    nx: int,
    ny: int,
) -> tuple[np.ndarray, float]:
    nx = max(1, nx)
    ny = max(1, ny)
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny
    grid = np.zeros((nx, ny), dtype=bool)
    for ix in range(nx):
        x = x0 + (ix + 0.5) * dx
        for iy in range(ny):
            y = y0 + (iy + 0.5) * dy
            grid[ix, iy] = not _is_hidden(probe, x, y)
    return grid, float(grid.mean()) if grid.size else 0.0


def _visibility_partition(
    probe: MaskProbe,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    parts: int,
    weights: Sequence[float] | None = None,
) -> list[float]:
    parts = max(1, parts)
    if parts == 1:
        return [x0, x1]
    samples_y = max(8, min(18, int(math.ceil((y1 - y0) * 60)) + 4))
    visible_positions: list[float] = []
    nx = max(192, parts * 6)
    for _ in range(3):
        dx = (x1 - x0) / nx
        visible_positions = []
        for ix in range(nx):
            x = x0 + (ix + 0.5) * dx
            if _column_has_visible(probe, x, y0, y1, samples_y):
                visible_positions.append(x)
        if len(visible_positions) >= parts:
            break
        nx *= 4

    if len(visible_positions) < parts:
        # The mask exposes fewer distinct visible columns than requested cells.
        return [x0 + (x1 - x0) * index / parts for index in range(parts + 1)]

    positions = np.asarray(visible_positions, dtype=np.float64)
    if weights is None or len(weights) != parts:
        raw_weights = [1.0] * parts
    else:
        raw_weights = [max(1e-6, _float(value, 1.0)) for value in weights]
    total_weight = sum(raw_weights)
    cumulative = 0.0
    targets: list[float] = []
    for weight in raw_weights[:-1]:
        cumulative += weight
        targets.append(x0 + (x1 - x0) * cumulative / total_weight)
    if len(positions) < parts or len(positions) < 2:
        return [x0 + (x1 - x0) * index / parts for index in range(parts + 1)]

    candidates = (positions[:-1] + positions[1:]) * 0.5
    boundaries = [x0]
    previous_index = -1
    for boundary_number, target in enumerate(targets, start=1):
        low = max(boundary_number - 1, previous_index + 1)
        high = len(positions) - parts + boundary_number - 1
        if low > high:
            return [x0 + (x1 - x0) * index / parts for index in range(parts + 1)]
        segment = candidates[low : high + 1]
        chosen = low + int(np.argmin(np.abs(segment - target)))
        boundaries.append(float(candidates[chosen]))
        previous_index = chosen
    boundaries.append(x1)
    return boundaries


def _column_has_visible(
    probe: MaskProbe, x: float, y0: float, y1: float, samples: int
) -> bool:
    for index in range(max(1, samples)):
        y = y0 + (index + 0.5) * (y1 - y0) / samples
        if not _is_hidden(probe, x, y):
            return True
    return False


def _is_hidden(probe: MaskProbe, x: float, y: float) -> bool:
    try:
        return bool(probe(x, y))
    except Exception:
        return False


def _measure_visible(probe: MaskProbe, rect: _Rect) -> float:
    nx = max(6, min(24, int(math.ceil(rect.w * 120))))
    ny = max(6, min(24, int(math.ceil(rect.h * 120))))
    visible_count = 0
    total = nx * ny
    for ix in range(nx):
        x = rect.x + (ix + 0.5) * rect.w / nx
        for iy in range(ny):
            y = rect.y + (iy + 0.5) * rect.h / ny
            if not _is_hidden(probe, x, y):
                visible_count += 1
    if visible_count == 0:
        # Check a denser grid before declaring a cell completely hidden.
        nx = max(nx * 2, 24)
        ny = max(ny * 2, 24)
        total = nx * ny
        for ix in range(nx):
            x = rect.x + (ix + 0.5) * rect.w / nx
            for iy in range(ny):
                y = rect.y + (iy + 0.5) * rect.h / ny
                if not _is_hidden(probe, x, y):
                    visible_count += 1
    return float(visible_count / total) if total else 0.0


def _glyph_from_style_id(style_id: Any) -> str:
    mapping = {
        "classic": "square",
        "minimal": "sans",
        "white": "sans",
        "rounded": "rounded",
        "outline": "sans",
        "champagne": "serif",
        "retro": "slab",
        "digital": "seven",
    }
    return mapping.get(str(style_id or "").lower(), "square")


def _canvas_aspect(canvas: dict[str, Any] | Sequence[float] | None) -> float:
    if isinstance(canvas, dict):
        width = _float(canvas.get("width"), 1.0)
        height = _float(canvas.get("height"), 1.0)
    elif isinstance(canvas, (list, tuple)) and len(canvas) >= 2:
        width = _float(canvas[0], 1.0)
        height = _float(canvas[1], 1.0)
    else:
        width = height = 1.0
    if width <= 0 or height <= 0 or not math.isfinite(width) or not math.isfinite(height):
        return 1.0
    return width / height


def _photo_aspect(photo: dict[str, Any]) -> float:
    value = _float(photo.get("aspect"), 0.0)
    if value > 0 and math.isfinite(value):
        return max(0.05, min(20.0, value))
    width = _float(photo.get("width"), 0.0)
    height = _float(photo.get("height"), 0.0)
    if width > 0 and height > 0:
        return max(0.05, min(20.0, width / height))
    return 1.0


def _float(value: Any, default: float) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
