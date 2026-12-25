from __future__ import annotations

import io
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import pytest

from yearly_photo.engine import compose
from yearly_photo.engine.compose import (
    PhotoLoadError,
    RenderCancelled,
    compose_poster_to_file,
    render_poster,
)
from yearly_photo.engine.year_art import (
    GLYPHS,
    get_style_presets,
    make_mask_probe,
    render_year_layer,
)
from yearly_photo.presets import get_presets as get_project_presets


def _year(
    text: str = "2026",
    *,
    style: dict | None = None,
    style_id: str | None = None,
    x: float = 0.5,
    y: float = 0.5,
    width: float = 0.84,
    height: float = 0.24,
    opacity: float = 1.0,
) -> dict:
    return {
        "text": text,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "styleId": style_id or (style or {}).get("id", "classic"),
        "style": style or {"id": "classic"},
        "opacity": opacity,
    }


def _save_rgb(path: Path, color: tuple[int, int, int], size=(120, 80)) -> str:
    Image.new("RGB", size, color).save(path)
    return str(path)


def _snapshot(
    tmp_path: Path,
    *,
    width: int = 200,
    height: int = 200,
    placements: list[dict] | None = None,
    photos: list[dict] | None = None,
    year: dict | None = None,
    background: str = "#ffffff",
) -> dict:
    if photos is None:
        red = _save_rgb(tmp_path / "red.png", (230, 30, 30), (width, height))
        blue = _save_rgb(tmp_path / "blue.png", (30, 60, 230), (width, height))
        photos = [
            {"id": "p_red", "name": "red.png", "path": red, "width": width, "height": height},
            {"id": "p_blue", "name": "blue.png", "path": blue, "width": width, "height": height},
        ]
    if placements is None:
        placements = [
            {
                "photoId": "p_red",
                "x": 0.0,
                "y": 0.0,
                "w": 1.0,
                "h": 0.5,
                "crop": {"zoom": 1.0, "x": 0.5, "y": 0.5},
            },
            {
                "photoId": "p_blue",
                "x": 0.0,
                "y": 0.5,
                "w": 1.0,
                "h": 0.5,
                "crop": {"zoom": 1.0, "x": 0.5, "y": 0.5},
            },
        ]
    if year is None:
        year = _year(
            style={
                "id": "test",
                "glyph": "square",
                "fill": "solid",
                "colors": ["#000000"],
                "stroke": 0,
                "tracking": 0.1,
                "weight": 1.0,
                "shadow": 0,
                "bevel": 0,
                "glow": 0,
            },
            width=0.5,
            height=0.45,
        )
    return {
        "version": 1,
        "name": "test",
        "canvas": {"width": width, "height": height, "aspect": f"{width}:{height}"},
        "background": background,
        "year": year,
        "photos": photos,
        "placements": placements,
        "export": {"format": "jpg", "quality": 95, "layer": "full"},
    }


def _decode_png_rgba(data: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as image:
        assert image.format == "PNG"
        return np.asarray(image.convert("RGBA")).copy()


def test_custom_glyphs_complete_and_preserve_digit_holes():
    for glyph in ("square", "rounded"):
        layer = render_year_layer(
            720,
            240,
            _year(
                "0689",
                width=0.92,
                height=0.84,
                style={
                    "id": "test",
                    "glyph": glyph,
                    "fill": "solid",
                    "colors": ["#ffffff"],
                    "shadow": 0,
                    "bevel": 0,
                    "glow": 0,
                },
            ),
        )
        alpha = np.asarray(layer.getchannel("A"))
        assert alpha.max() == 255
        ink = alpha >= 128
        ys, xs = np.nonzero(ink)
        assert xs.min() > 20 and xs.max() < 700
        assert ys.min() > 5 and ys.max() < 235
        # 0, 6 and 9 each enclose one hole; 8 encloses two.
        from scipy.ndimage import label

        bg_labels, count = label(~ink, structure=np.ones((3, 3), dtype=int))
        exterior = set(
            np.concatenate(
                [
                    bg_labels[0, :],
                    bg_labels[-1, :],
                    bg_labels[:, 0],
                    bg_labels[:, -1],
                ]
            ).tolist()
        )
        holes = sum(1 for index in range(1, count + 1) if index not in exterior)
        assert holes == 5

    seven = render_year_layer(
        520,
        300,
        _year(
            "2026",
            width=0.90,
            height=0.56,
            style={
                "id": "digital-clock",
                "glyph": "seven",
                "fill": "solid",
                "colors": ["#ff6b5e"],
                "shadow": 0,
                "bevel": 0,
                "glow": 0,
            },
        ),
    )
    alpha7 = np.asarray(seven.getchannel("A"))
    assert alpha7.max() > 240
    # Vertical bars exist in the upper and lower halves of several digits.
    ink7 = alpha7 >= 160
    for second_half in (slice(55, 125), slice(165, 235)):
        projection = ink7[second_half, :].sum(axis=0)
        runs = np.count_nonzero((projection[:-1] > 8) & (projection[1:] > 8))
        assert runs > 15


@pytest.mark.parametrize("glyph", GLYPHS)
def test_all_six_glyphs_render_all_digits(glyph):
    layer = render_year_layer(
        900,
        260,
        _year(
            "0123456789",
            width=0.94,
            height=0.72,
            style={
                "id": "test",
                "glyph": glyph,
                "fill": "gradient",
                "colors": ["#e7f0ff", "#ffb28a"],
                "angle": 25,
                "shadow": 0.15,
                "bevel": 0.25,
                "glow": 0,
            },
        ),
    )
    assert layer.mode == "RGBA"
    assert layer.size == (900, 260)
    alpha = np.asarray(layer.getchannel("A"))
    assert alpha.max() > 200
    # Ten separate characters should form a wide, non-trivial ink band.
    cols = np.nonzero((alpha > 80).any(axis=0))[0]
    assert cols.size > 500


def test_all_eight_project_presets_and_extended_style_fields():
    presets = get_project_presets()
    assert len(presets) == 8
    assert set(get_style_presets()) == {
        "classic",
        "simple-gradient",
        "pure-white",
        "soft-rounded",
        "outline",
        "champagne",
        "retro-print",
        "digital-clock",
    }
    rendered: dict[str, np.ndarray] = {}
    for preset in presets:
        year = _year("2026", style=dict(preset), width=0.86, height=0.42)
        layer = render_year_layer(480, 240, year)
        rgba = np.asarray(layer)
        assert rgba.shape == (240, 480, 4)
        assert rgba[..., 3].max() > 180
        rendered[preset["id"]] = rgba

    # Minimal alias used by the frontend resolves to the same gradient style.
    minimal_alias = render_year_layer(
        480,
        240,
        _year(
            "2026",
            style={
                "id": "minimal",
                "glyph": "square",
                "fill": "gradient",
                "colors": ["#ff7099", "#ffdf52"],
                "shadow": 0.2,
                "bevel": 0.1,
            },
            width=0.86,
            height=0.42,
        ),
    )
    assert np.asarray(minimal_alias)[..., 3].max() > 200

    # Hollow outline keeps the inner counter transparent.
    outline = render_year_layer(
        360,
        300,
        _year(
            "0",
            style={
                "id": "outline",
                "glyph": "sans",
                "fill": "outline",
                "colors": ["#ffffff"],
                "stroke": 0.028,
                "shadow": 0,
                "bevel": 0,
                "glow": 0,
            },
            width=0.48,
            height=0.66,
        ),
    )
    outline_alpha = np.asarray(outline.getchannel("A"))
    assert outline_alpha[150, 180] < 10
    assert outline_alpha.max() > 230

    # Retro print exposes a clearly coloured offset shadow.
    retro = rendered["retro-print"]
    opaque = retro[..., 3] > 120
    red_shadow = (
        opaque
        & (retro[..., 0] > 100)
        & (retro[..., 1] < 115)
        & (retro[..., 2] < 100)
    )
    assert red_shadow.sum() > 150

    # Digital glow extends beyond the crisp seven-segment silhouette.
    digital = rendered["digital-clock"]
    assert ((digital[..., 3] > 5) & (digital[..., 3] < 245)).sum() > 2000

    # Classic bevel produces bright and dark relief on the same opaque digit.
    classic = rendered["classic"]
    lum = (
        classic[..., :3].astype(np.float32).mean(axis=2)
    )
    strong = classic[..., 3] > 250
    assert lum[strong].std() > 12
    assert lum[strong].max() - lum[strong].min() > 70

    # hardShadow and sheen are effective frontend controls.
    hard_a = np.asarray(
        render_year_layer(
            420,
            240,
            _year(
                "2026",
                style={
                    "id": "retro-print",
                    "glyph": "slab",
                    "fill": "solid",
                    "colors": ["#f4e8ce"],
                    "shadow": 1,
                    "shadowColor": "#2577dd",
                    "hardShadow": True,
                    "shadowX": 0.11,
                    "shadowY": 0.12,
                    "shadowBlur": 0.12,
                    "bevel": 0,
                },
                width=0.82,
                height=0.4,
            ),
        )
    )
    blue_shadow = (
        (hard_a[..., 3] > 220)
        & (hard_a[..., 2] > 170)
        & (hard_a[..., 0] < 100)
    )
    assert blue_shadow.sum() > 100

    plain = np.asarray(
        render_year_layer(
            420,
            240,
            _year(
                "2026",
                style={
                    "id": "test",
                    "glyph": "square",
                    "fill": "gradient",
                    "colorMode": "per-digit",
                    "colors": ["#8aa8d8", "#d6a56d", "#f0bd74", "#ffd9b3"],
                    "bevel": 0.7,
                    "sheen": 0,
                    "shadow": 0,
                },
                width=0.84,
                height=0.42,
            ),
        )
    )
    glossy = np.asarray(
        render_year_layer(
            420,
            240,
            _year(
                "2026",
                style={
                    "id": "test",
                    "glyph": "square",
                    "fill": "gradient",
                    "colorMode": "per-digit",
                    "colors": ["#8aa8d8", "#d6a56d", "#f0bd74", "#ffd9b3"],
                    "bevel": 0.7,
                    "sheen": 1.4,
                    "shadow": 0,
                },
                width=0.84,
                height=0.42,
            ),
        )
    )
    opaque_square = (plain[..., 3] > 250) & (glossy[..., 3] > 250)
    assert np.abs(
        glossy[..., :3].astype(np.int16) - plain[..., :3].astype(np.int16)
    )[opaque_square].mean() > 1.0


def test_year_fill_gradient_tracking_stroke_shadow_opacity_and_probe():
    width, height = 800, 320
    per_digit = np.asarray(
        render_year_layer(
            width,
            height,
            _year(
                "2026",
                width=0.84,
                height=0.48,
                style={
                    "id": "test",
                    "glyph": "square",
                    "fill": "gradient",
                    "colorMode": "per-digit",
                    "colors": ["#e51b23", "#24cc3b", "#244be5", "#eadf24"],
                    "angle": 0,
                    "shadow": 0,
                    "bevel": 0,
                    "glow": 0,
                },
            ),
        )
    )
    solid = per_digit[..., 3] > 250
    core_left = int(round(width * (0.5 - 0.42)))
    digit_w = int(round(width * 0.84 / 4))
    means = []
    for index in range(4):
        sl = slice(core_left + index * digit_w + 8, core_left + (index + 1) * digit_w - 8)
        pixels = per_digit[:, sl, :3][solid[:, sl]].astype(np.float32)
        assert pixels.shape[0] > 100
        means.append(pixels.mean(axis=0))
    assert means[0][0] > means[0][1] * 1.8 and means[0][0] > means[0][2] * 1.8
    assert means[1][1] > means[1][0] * 1.8 and means[1][1] > means[1][2] * 1.8
    assert means[2][2] > means[2][0] * 1.8 and means[2][2] > means[2][1] * 1.8
    assert means[3][0] > means[3][2] * 1.8 and means[3][1] > means[3][2] * 1.8

    # Global gradient follows angle.
    horizontal = np.asarray(
        render_year_layer(
            600,
            240,
            _year(
                "00",
                width=0.72,
                height=0.46,
                style={
                    "id": "test",
                    "glyph": "square",
                    "fill": "gradient",
                    "colorMode": "global",
                    "colors": ["#e02020", "#2040e0"],
                    "angle": 90,
                    "shadow": 0,
                    "bevel": 0,
                },
            ),
        )
    )
    mask_h = horizontal[..., 3] > 250
    ys, xs = np.nonzero(mask_h)
    left_rgb = horizontal[:, xs.min() + 8, :3][mask_h[:, xs.min() + 8]].mean(axis=0)
    right_rgb = horizontal[:, xs.max() - 8, :3][mask_h[:, xs.max() - 8]].mean(axis=0)
    assert left_rgb[0] > left_rgb[2] + 60
    assert right_rgb[2] > right_rgb[0] + 60

    def alpha_row(style: dict, text: str = "00") -> np.ndarray:
        return np.asarray(
            render_year_layer(
                500,
                240,
                _year(
                    text,
                    width=0.76,
                    height=0.48,
                    style={
                        "id": "test",
                        "glyph": "square",
                        "fill": "solid",
                        "colors": ["#ffffff"],
                        "shadow": 0,
                        "bevel": 0,
                        **style,
                    },
                ),
            ).getchannel("A")
        )

    tight = alpha_row({"tracking": -0.15})
    loose = alpha_row({"tracking": 0.45})

    def middle_gap(alpha: np.ndarray) -> int:
        cols = (alpha > 100).any(axis=0)
        idx = np.nonzero(cols)[0]
        span = cols[idx[0] : idx[-1] + 1]
        runs = []
        start = None
        for i, value in enumerate(span):
            if not value and start is None:
                start = i
            elif value and start is not None:
                runs.append(i - start)
                start = None
        return max(runs, default=0)

    assert middle_gap(loose) > middle_gap(tight) + 15

    no_stroke = alpha_row({"stroke": 0})
    thick_stroke = alpha_row({"stroke": 0.07})
    assert (thick_stroke > 20).sum() > (no_stroke > 20).sum() * 1.1

    no_shadow_layer = render_year_layer(
        500,
        260,
        _year(
            "8",
            style={
                "id": "test",
                "glyph": "square",
                "fill": "solid",
                "colors": ["#ffffff"],
                "shadow": 0,
                "bevel": 0,
            },
            width=0.34,
            height=0.45,
        ),
    )
    shadow_layer = render_year_layer(
        500,
        260,
        _year(
            "8",
            style={
                "id": "test",
                "glyph": "square",
                "fill": "solid",
                "colors": ["#ffffff"],
                "shadow": 1.3,
                "shadowX": 0.08,
                "shadowY": 0.11,
                "shadowBlur": 0.08,
                "bevel": 0,
            },
            width=0.34,
            height=0.45,
        ),
    )
    bbox_a = no_shadow_layer.getchannel("A").getbbox()
    bbox_b = shadow_layer.getchannel("A").getbbox()
    assert bbox_a and bbox_b
    assert bbox_b[2] > bbox_a[2] and bbox_b[3] > bbox_a[3]

    full_opacity = alpha_row({"opacity": 1.0})
    partial = np.asarray(
        render_year_layer(
            500,
            240,
            _year(
                "00",
                width=0.76,
                height=0.48,
                opacity=0.35,
                style={
                    "id": "test",
                    "glyph": "square",
                    "fill": "solid",
                    "colors": ["#ffffff"],
                    "shadow": 0,
                    "bevel": 0,
                },
            ),
        ).getchannel("A")
    )
    assert 70 <= partial.max() <= 100
    assert full_opacity.max() == 255

    probe = make_mask_probe(
        _year(
            "8",
            style={
                "id": "test",
                "glyph": "square",
                "fill": "solid",
                "colors": ["#ffffff"],
                "shadow": 0,
                "bevel": 0,
            },
            width=0.4,
            height=0.6,
        ),
        width=320,
    )
    assert 0.0 <= probe(0.5, 0.5) <= 1.0
    assert probe(0.02, 0.02) == 0.0
    assert probe.bounds is not None


def test_compose_layers_formats_resolution_and_year_after_wall(tmp_path):
    snapshot = _snapshot(tmp_path, width=200, height=100)
    wall_data = render_poster(snapshot, output_size=(400, 200), layer="wall", fmt="png")
    assert wall_data.startswith(b"\x89PNG\r\n\x1a\n")
    wall = np.asarray(Image.open(io.BytesIO(wall_data)).convert("RGB"))
    assert wall.shape == (200, 400, 3)
    assert wall[20, 20, 0] > 180 and wall[180, 20, 2] > 170

    full_data = render_poster(snapshot, output_size=(400, 200), layer="full", fmt="jpg", quality=92)
    assert full_data.startswith(b"\xff\xd8")
    with Image.open(io.BytesIO(full_data)) as decoded:
        assert decoded.format == "JPEG" and decoded.mode == "RGB"
        full = np.asarray(decoded).copy()
    assert full.shape == (200, 400, 3)

    year_data = render_poster(snapshot, output_size=(400, 200), layer="year")
    assert year_data.startswith(b"\x89PNG\r\n\x1a\n")
    year_rgba = _decode_png_rgba(year_data)
    assert year_rgba.shape == (200, 400, 4)
    assert year_rgba[5, 5, 3] == 0
    opaque_ys, opaque_xs = np.nonzero(year_rgba[..., 3] > 250)
    assert opaque_ys.size > 100
    py, px = int(opaque_ys[len(opaque_ys) // 2]), int(opaque_xs[len(opaque_xs) // 2])
    wall_pixel = wall[py, px].astype(int)
    full_pixel = full[py, px].astype(int)
    assert np.abs(full_pixel - wall_pixel).sum() > 100

    with pytest.raises(ValueError):
        render_poster(snapshot, layer="year", fmt="jpg")
    with pytest.raises(ValueError):
        render_poster(snapshot, layer="unknown", fmt="png")
    with pytest.raises(ValueError):
        render_poster(snapshot, layer="wall", fmt="gif")

    # output_size as a long edge keeps the canvas aspect.
    long_edge = render_poster(snapshot, output_size=500, layer="wall", fmt="png")
    with Image.open(io.BytesIO(long_edge)) as edge_image:
        assert edge_image.size == (500, 250)


def test_crop_focus_zoom_no_stretch_exif_and_transparent_source(tmp_path):
    source = tmp_path / "stripes.png"
    rgb = Image.new("RGB", (300, 100))
    draw = ImageDraw.Draw(rgb)
    draw.rectangle((0, 0, 99, 99), fill=(20, 200, 30))
    draw.rectangle((100, 0, 199, 99), fill=(220, 30, 30))
    draw.rectangle((200, 0, 299, 99), fill=(30, 50, 220))
    rgb.save(source)
    photo = {"id": "p", "name": source.name, "path": str(source), "width": 300, "height": 100}

    def render_crop(zoom: float, focus: float, size=(100, 100)) -> np.ndarray:
        snap = _snapshot(
            tmp_path,
            width=100,
            height=100,
            photos=[photo],
            placements=[
                {
                    "photoId": "p",
                    "x": 0,
                    "y": 0,
                    "w": 1,
                    "h": 1,
                    "crop": {"zoom": zoom, "x": focus, "y": 0.5},
                }
            ],
        )
        data = render_poster(snap, output_size=size, layer="wall", fmt="png")
        return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))

    centered = render_crop(1.0, 0.5)
    assert centered[:, :, 0].mean() > 190
    assert centered[:, :, 1].mean() < 70 and centered[:, :, 2].mean() < 70
    right_focus = render_crop(1.0, 0.98)
    assert right_focus[:, :, 2].mean() > 180 and right_focus[:, :, 0].mean() < 80
    zoomed = render_crop(2.5, 0.5)
    assert zoomed[:, :, 0].mean() > 190 and zoomed[:, :, 2].mean() < 80

    # EXIF orientation 6 rotates the 200x100 landscape into a 100x200 portrait.
    exif_source = tmp_path / "exif.jpg"
    raw = Image.new("RGB", (200, 100), (230, 25, 25))
    ImageDraw.Draw(raw).rectangle((100, 0, 199, 99), fill=(25, 40, 225))
    exif = Image.Exif()
    exif[0x0112] = 6
    raw.save(exif_source, exif=exif, quality=98)
    exif_photo = {"id": "exif", "name": "exif.jpg", "path": str(exif_source), "width": 100, "height": 200}
    exif_snap = _snapshot(
        tmp_path,
        width=100,
        height=200,
        photos=[exif_photo],
        placements=[{"photoId": "exif", "x": 0, "y": 0, "w": 1, "h": 1, "crop": {"zoom": 1, "x": 0.5, "y": 0.5}}],
    )
    exif_data = render_poster(exif_snap, output_size=(100, 200), layer="wall", fmt="png")
    oriented = np.asarray(Image.open(io.BytesIO(exif_data)).convert("RGB"))
    assert oriented[30, 50, 0] > 180 and oriented[30, 50, 2] < 80
    assert oriented[170, 50, 2] > 160 and oriented[170, 50, 0] < 90

    # A transparent PNG composites over the configured wall background.
    transparent_path = tmp_path / "alpha.png"
    transparent = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    ImageDraw.Draw(transparent).rectangle((50, 0, 99, 99), fill=(245, 245, 245, 255))
    transparent.save(transparent_path)
    alpha_photo = {"id": "alpha", "name": "alpha.png", "path": str(transparent_path), "width": 100, "height": 100}
    alpha_snap = _snapshot(
        tmp_path,
        width=100,
        height=100,
        photos=[alpha_photo],
        placements=[{"photoId": "alpha", "x": 0, "y": 0, "w": 1, "h": 1}],
        background="#10a850",
    )
    alpha_data = render_poster(alpha_snap, output_size=(100, 100), layer="wall", fmt="png")
    alpha_rgb = np.asarray(Image.open(io.BytesIO(alpha_data)).convert("RGB"))
    assert np.abs(alpha_rgb[50, 20].astype(int) - np.array([16, 168, 80])).max() <= 2
    assert alpha_rgb[50, 80].min() >= 243


def test_missing_corrupt_photos_warnings_and_strict_error(tmp_path):
    good = _save_rgb(tmp_path / "good.png", (230, 30, 30), (100, 100))
    corrupt = tmp_path / "broken.jpg"
    corrupt.write_bytes(b"not a real image")
    missing = tmp_path / "missing.png"
    photos = [
        {"id": "good", "path": good},
        {"id": "broken", "path": str(corrupt)},
        {"id": "missing", "path": str(missing)},
    ]
    placements = [
        {"photoId": "good", "x": 0.0, "y": 0.0, "w": 1 / 3, "h": 1.0},
        {"photoId": "broken", "x": 1 / 3, "y": 0.0, "w": 1 / 3, "h": 1.0},
        {"photoId": "missing", "x": 2 / 3, "y": 0.0, "w": 1 / 3, "h": 1.0},
    ]
    snap = _snapshot(
        tmp_path,
        width=300,
        height=100,
        photos=photos,
        placements=placements,
        background="#00a050",
    )
    warnings: list[dict] = []
    callback_warnings: list[dict] = []
    data = render_poster(
        snap,
        layer="wall",
        fmt="png",
        warnings_out=warnings,
        on_warning=callback_warnings.append,
    )
    rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    assert rgb[50, 50, 0] > 200 and rgb[50, 50, 1] < 80
    assert np.abs(rgb[50, 150].astype(int) - np.array([0, 160, 80])).max() <= 2
    assert np.abs(rgb[50, 250].astype(int) - np.array([0, 160, 80])).max() <= 2
    assert len(warnings) == 2 == len(callback_warnings)
    assert {item["placementIndex"] for item in warnings} == {1, 2}
    assert warnings[0]["photoId"] == "broken" and "无法解码" in warnings[0]["reason"]
    assert warnings[1]["photoId"] == "missing" and "不存在" in warnings[1]["reason"]

    with pytest.raises(PhotoLoadError) as exc_info:
        render_poster(snap, layer="wall", fmt="png", strict_photos=True)
    assert exc_info.value.photo_id == "broken"
    assert exc_info.value.placement_index == 1

    unknown = dict(snap)
    unknown["placements"] = [{"photoId": "does-not-exist", "x": 0, "y": 0, "w": 1, "h": 1}]
    with pytest.raises(PhotoLoadError, match="找不到 photoId"):
        render_poster(unknown, layer="wall", fmt="png", strict_photos=True)


def test_atomic_write_cancel_progress_and_source_protection(tmp_path):
    snap = _snapshot(tmp_path, width=160, height=120)
    target = tmp_path / "poster.png"
    target.write_bytes(b"old-poster")
    broken_snap = dict(snap)
    broken_snap["photos"] = [{"id": "p_red", "path": str(tmp_path / "missing.png")}]
    with pytest.raises(PhotoLoadError):
        compose_poster_to_file(
            broken_snap,
            target,
            output_size=(160, 120),
            layer="full",
            fmt="png",
            strict_photos=True,
        )
    assert target.read_bytes() == b"old-poster"
    assert not list(tmp_path.glob(".poster.png.*.tmp"))

    progress: list[tuple[float, str]] = []
    returned = compose_poster_to_file(
        snap,
        target,
        output_size=(160, 120),
        layer="full",
        fmt="png",
        progress_callback=lambda fraction, text: progress.append((fraction, text)),
    )
    assert returned == str(target)
    assert target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert progress[0][0] == 0.0 and progress[-1][0] == 1.0
    assert all(progress[i][0] <= progress[i + 1][0] for i in range(len(progress) - 1))

    protected = Path(snap["photos"][0]["path"])
    original_bytes = protected.read_bytes()
    with pytest.raises(ValueError, match="不能覆盖原始照片"):
        compose_poster_to_file(snap, protected, fmt="png")
    assert protected.read_bytes() == original_bytes

    cancelled_target = tmp_path / "cancelled.png"
    with pytest.raises(RenderCancelled):
        compose_poster_to_file(
            snap,
            cancelled_target,
            fmt="png",
            cancel_callback=lambda: True,
        )
    assert not cancelled_target.exists()
    assert not list(tmp_path.glob(".cancelled.png.*.tmp"))


def test_layout_output_integrates_with_compositor(tmp_path):
    layout = pytest.importorskip(
        "yearly_photo.engine.layout",
        reason="layout 模块由并行开发任务提供",
    )
    colors = [
        (25, 80, 150),
        (50, 130, 180),
        (80, 170, 160),
        (210, 165, 65),
        (225, 110, 55),
        (190, 55, 50),
        (235, 205, 130),
        (95, 85, 150),
        (50, 140, 85),
        (200, 90, 120),
        (35, 95, 125),
        (230, 145, 80),
    ]
    photos = []
    for index, color in enumerate(colors):
        path = tmp_path / f"layout-{index}.png"
        Image.new("RGB", (160, 100 + (index % 3) * 25), color).save(path)
        aspect = 160 / (100 + (index % 3) * 25)
        photos.append(
            {
                "id": f"p_{index}",
                "name": path.name,
                "path": str(path),
                "width": 160,
                "height": 100 + (index % 3) * 25,
                "aspect": aspect,
                "warmth": -0.7 + index / 10.0,
                "brightness": 0.35 + (index % 4) * 0.12,
                "saturation": 0.55,
                "palette": ["#4477aa", "#d89550"],
            }
        )
    canvas = {"width": 480, "height": 320, "aspect": "3:2"}
    year = _year(
        "2026",
        width=0.76,
        height=0.25,
        style={
            "id": "classic",
            "glyph": "square",
            "fill": "gradient",
            "colors": ["#7894ad", "#c8b69f", "#e8c69e", "#fbe7d0"],
            "shadow": 0.6,
            "bevel": 0.8,
        },
    )
    result = layout.arrange(
        photos,
        canvas,
        year,
        {
            "mode": "mosaic",
            "avoidYear": True,
            "colorOrder": "warm-cool",
            "seed": 7,
            "variant": 0,
            "mask_probe": make_mask_probe(year, width=480, height=320),
        },
    )
    placements = result["placements"]
    assert placements
    for item in placements:
        assert -1e-6 <= item["x"] <= 1 + 1e-6
        assert -1e-6 <= item["y"] <= 1 + 1e-6
        assert 0 < item["w"] <= 1 + 1e-6
        assert 0 < item["h"] <= 1 + 1e-6
        assert item["x"] + item["w"] <= 1 + 1e-4
        assert item["y"] + item["h"] <= 1 + 1e-4
    snapshot = {
        "version": 1,
        "canvas": canvas,
        "year": year,
        "photos": photos,
        "placements": placements,
        "export": {"format": "png", "quality": 95, "layer": "full"},
    }
    data = render_poster(snapshot, output_size=(480, 320), layer="full", fmt="png")
    image = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    assert image.shape == (320, 480, 3)
    assert image.std() > 12
    # Year pixels visibly cover the centre band.
    wall = np.asarray(
        Image.open(
            io.BytesIO(render_poster(snapshot, output_size=(480, 320), layer="wall", fmt="png"))
        ).convert("RGB")
    )
    assert np.abs(image.astype(np.int16) - wall.astype(np.int16)).max() > 80

