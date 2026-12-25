from __future__ import annotations

import math
import re
import time
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image

from yearly_photo.engine.layout import arrange
from yearly_photo.engine.photo_library import PhotoLibrary


def _sample_photos(count: int, aspect_mode: str = "mixed") -> list[dict]:
    photos = []
    for index in range(count):
        if aspect_mode == "mixed":
            aspect = 1.6 if index % 3 == 0 else (0.65 if index % 3 == 1 else 1.0)
        elif aspect_mode == "landscape":
            aspect = 1.8 if index % 2 else 1.35
        elif aspect_mode == "portrait":
            aspect = 0.6 if index % 2 else 0.8
        else:
            aspect = 1.0
        warmth = -1.0 + 2.0 * index / max(1, count - 1)
        brightness = 0.15 + 0.75 * ((index * 7) % max(2, count)) / max(1, count - 1)
        saturation = 0.2 + 0.7 * ((index * 5) % max(2, count)) / max(1, count - 1)
        photos.append(
            {
                "id": f"p{index:03d}",
                "aspect": aspect,
                "warmth": warmth,
                "brightness": brightness,
                "saturation": saturation,
                "lab": [brightness * 100, warmth * 30 * saturation, warmth * 55 * saturation],
                "palette": ["#2266CC" if warmth < 0 else "#DD6611"],
                "capturedAt": (
                    f"2026-{1 + index % 12:02d}-{1 + index % 28:02d}T12:00:00"
                    if index % 4 != 0
                    else None
                ),
            }
        )
    return photos


def _year(glyph: str = "square") -> dict:
    return {
        "text": "2026",
        "x": 0.5,
        "y": 0.5,
        "width": 0.84,
        "height": 0.22,
        "styleId": glyph,
        "style": {"glyph": glyph, "tracking": 0.0, "weight": 1.0},
    }


def _options(**overrides) -> dict:
    values = {
        "mode": "mosaic",
        "avoidYear": True,
        "colorOrder": "warm-cool",
        "reverse": False,
        "seed": 2026,
        "variant": 0,
    }
    values.update(overrides)
    return values


def _assert_partition(result: dict, photos: list[dict], canvas: dict) -> None:
    placements = result["placements"]
    expected_ids = Counter(str(photo["id"]) for photo in photos)
    actual_ids = Counter(placement["photoId"] for placement in placements)
    assert actual_ids == expected_ids
    assert all(count == 1 for count in actual_ids.values())
    assert len(placements) == len(photos)

    tol = 2e-9
    total_area = 0.0
    for placement in placements:
        x, y, w, h = (
            placement["x"],
            placement["y"],
            placement["w"],
            placement["h"],
        )
        assert -tol <= x <= 1.0 + tol
        assert -tol <= y <= 1.0 + tol
        assert w > 0 and h > 0
        assert x + w <= 1.0 + tol
        assert y + h <= 1.0 + tol
        total_area += w * h
        crop = placement["crop"]
        assert crop["zoom"] >= 1.0
        assert 0.0 <= crop["x"] <= 1.0
        assert 0.0 <= crop["y"] <= 1.0
        assert isinstance(placement["locked"], bool)
        assert 0.0 <= placement["visible"] <= 1.0 + 1e-12
    assert math.isclose(total_area, 1.0, rel_tol=0.0, abs_tol=2e-9)

    for i, first in enumerate(placements):
        ax2 = first["x"] + first["w"] - tol
        ay2 = first["y"] + first["h"] - tol
        for second in placements[i + 1 :]:
            bx2 = second["x"] + second["w"] - tol
            by2 = second["y"] + second["h"] - tol
            overlap_w = min(ax2, bx2) - max(first["x"] + tol, second["x"] + tol)
            overlap_h = min(ay2, by2) - max(first["y"] + tol, second["y"] + tol)
            assert not (overlap_w > 0 and overlap_h > 0)

    # Direct point coverage verifies edge-to-edge seams, including canvas edges.
    for gx in range(13):
        for gy in range(11):
            px = (gx + 0.371) / 13
            py = (gy + 0.613) / 11
            owners = [
                placement
                for placement in placements
                if placement["x"] - tol <= px <= placement["x"] + placement["w"] + tol
                and placement["y"] - tol <= py <= placement["y"] + placement["h"] + tol
            ]
            assert len(owners) == 1

    metrics = result["metrics"]
    assert metrics["fullyHidden"] == sum(
        1 for placement in placements if placement["visible"] <= 1e-9
    )
    assert metrics["visibleCount"] == len(placements) - metrics["fullyHidden"]
    assert metrics["photoCount"] == len(photos)
    assert metrics["placementCount"] == len(placements)
    assert 0.0 <= metrics["avgCrop"] <= 1.0
    assert 0.0 <= metrics["maxCrop"] <= 1.0
    assert metrics["maxCrop"] + 1e-12 >= metrics["avgCrop"]
    assert metrics["averageCrop"] == metrics["avgCrop"]
    assert metrics["visibleRatio"] == metrics["avgVisible"]
    assert 0.0 <= metrics["score"] <= 100.0

    canvas_aspect = canvas["width"] / canvas["height"]
    photo_map = {str(photo["id"]): photo for photo in photos}
    crop_values = []
    for placement in placements:
        source_aspect = photo_map[placement["photoId"]]["aspect"]
        cell_aspect = placement["w"] * canvas_aspect / placement["h"]
        crop = 1.0 - min(source_aspect / cell_aspect, cell_aspect / source_aspect)
        crop_values.append(crop)
    assert math.isclose(metrics["avgCrop"], sum(crop_values) / len(crop_values), abs_tol=1e-10)
    assert math.isclose(metrics["maxCrop"], max(crop_values), abs_tol=1e-10)


@pytest.mark.parametrize("count", [1, 5, 20, 30, 61, 100, 150])
@pytest.mark.parametrize("mode", ["mosaic", "rows"])
def test_mixed_counts_cover_everything_once(count: int, mode: str) -> None:
    photos = _sample_photos(count)
    canvas = {"width": 4096, "height": 4096}
    result = arrange(photos, canvas, _year("square"), _options(mode=mode))
    _assert_partition(result, photos, canvas)
    assert result["metrics"]["fullyHidden"] == 0
    assert result["metrics"]["visibleCount"] == count
    if mode == "rows":
            heights = [placement["h"] for placement in result["placements"]]
            assert max(heights) - min(heights) < 2e-9


@pytest.mark.parametrize("aspect_mode", ["landscape", "portrait", "mixed"])
@pytest.mark.parametrize("canvas", [{"width": 4096, "height": 4096}, {"width": 4096, "height": 6144}])
@pytest.mark.parametrize("mode", ["mosaic", "rows"])
def test_extreme_orientations_and_canvas_ratios(aspect_mode: str, canvas: dict, mode: str) -> None:
    photos = _sample_photos(30, aspect_mode)
    result = arrange(
        photos,
        canvas,
        _year("sans"),
        _options(mode=mode, avoidYear=True),
    )
    _assert_partition(result, photos, canvas)
    assert result["metrics"]["fullyHidden"] == 0


@pytest.mark.parametrize(
    "glyph", ["square", "rounded", "sans", "serif", "slab", "seven"]
)
@pytest.mark.parametrize("mode", ["mosaic", "rows"])
def test_estimated_glyph_avoidance_never_fully_hides(glyph: str, mode: str) -> None:
    photos = _sample_photos(61)
    canvas = {"width": 4096, "height": 4096}
    result = arrange(photos, canvas, _year(glyph), _options(mode=mode, avoidYear=True))
    _assert_partition(result, photos, canvas)
    assert result["metrics"]["fullyHidden"] == 0
    assert all(placement["visible"] > 0 for placement in result["placements"])


def _block_mask_probe(x: float, y: float) -> bool:
    if not (0.08 <= x <= 0.92 and 0.39 <= y <= 0.61):
        return False
    digit_width = 0.12
    for index in range(4):
        left = 0.13 + index * 0.20
        local_x = (x - left) / digit_width
        local_y = (y - 0.39) / 0.22
        if 0.0 <= local_x <= 1.0 and 0.0 <= local_y <= 1.0:
            left_stem = local_x < 0.25
            right_stem = local_x > 0.75
            top_bar = local_y < 0.18
            bottom_bar = local_y > 0.82
            middle_bar = 0.42 <= local_y <= 0.58 and index % 2 == 0
            if left_stem or right_stem or top_bar or bottom_bar or middle_bar:
                return True
    return False


@pytest.mark.parametrize("count", [5, 61, 100])
@pytest.mark.parametrize("mode", ["mosaic", "rows"])
def test_injected_mask_probe_avoids_actual_strokes(count: int, mode: str) -> None:
    photos = _sample_photos(count)
    canvas = {"width": 4096, "height": 4096}
    result = arrange(
        photos,
        canvas,
        _year("square"),
        _options(mode=mode, avoidYear=True, mask_probe=_block_mask_probe),
    )
    _assert_partition(result, photos, canvas)
    assert result["metrics"]["fullyHidden"] == 0
    assert result["metrics"]["visibleCount"] == count
    assert all(placement["visible"] > 0 for placement in result["placements"])


def test_random_order_seed_is_reproducible_and_reverse_flips_sequence() -> None:
    photos = _sample_photos(61)
    canvas = {"width": 4096, "height": 4096}
    options = _options(mode="mosaic", avoidYear=False, colorOrder="random", seed=731)
    first = arrange(photos, canvas, _year(), options)
    second = arrange(photos, canvas, _year(), options)
    assert first == second
    different = arrange(photos, canvas, _year(), {**options, "seed": 732})
    assert [p["photoId"] for p in first["placements"]] != [
        p["photoId"] for p in different["placements"]
    ]

    rows_forward = arrange(
        photos,
        canvas,
        _year(),
        _options(mode="rows", avoidYear=False, reverse=False),
    )
    rows_reverse = arrange(
        photos,
        canvas,
        _year(),
        _options(mode="rows", avoidYear=False, reverse=True),
    )
    photo_map = {photo["id"]: photo for photo in photos}
    for result, reverse in ((rows_forward, False), (rows_reverse, True)):
        rows: dict[float, list[dict]] = {}
        for placement in result["placements"]:
            rows.setdefault(round(placement["y"], 8), []).append(placement)
        for row in rows.values():
            ordered = sorted(row, key=lambda placement: placement["x"])
            warmth = [photo_map[item["photoId"]]["warmth"] for item in ordered]
            assert warmth == sorted(warmth, reverse=reverse)


@pytest.mark.parametrize("order", ["warm-cool", "cluster", "brightness", "time", "manual"])
@pytest.mark.parametrize("reverse", [False, True])
def test_other_colour_orders_preserve_inventory(order: str, reverse: bool) -> None:
    photos = _sample_photos(30)
    canvas = {"width": 4096, "height": 4096}
    result = arrange(
        photos,
        canvas,
        _year(),
        _options(mode="mosaic", avoidYear=False, colorOrder=order, reverse=reverse),
    )
    _assert_partition(result, photos, canvas)


def test_variant_and_canvas_pair_are_supported() -> None:
    photos = _sample_photos(30)
    first = arrange(
        photos,
        (1600, 900),
        _year(),
        _options(mode="rows", avoidYear=False, variant=0),
    )
    variant = arrange(
        photos,
        (1600, 900),
        _year(),
        _options(mode="rows", avoidYear=False, variant=2),
    )
    _assert_partition(first, photos, {"width": 1600, "height": 900})
    _assert_partition(variant, photos, {"width": 1600, "height": 900})
    assert first != variant


def test_empty_and_single_photo_cases() -> None:
    canvas = {"width": 100, "height": 100}
    empty = arrange([], canvas, _year(), _options())
    assert empty["placements"] == []
    assert empty["metrics"]["photoCount"] == 0

    single_photo = _sample_photos(1)
    single = arrange(single_photo, canvas, _year(), _options())
    _assert_partition(single, single_photo, canvas)
    assert single["placements"][0]["zone"] == "full"


def test_150_photos_layout_finishes_quickly() -> None:
    photos = _sample_photos(150)
    canvas = {"width": 4096, "height": 4096}
    started = time.perf_counter()
    mosaic = arrange(photos, canvas, _year(), _options(mode="mosaic"))
    rows = arrange(photos, canvas, _year(), _options(mode="rows"))
    elapsed = time.perf_counter() - started
    assert elapsed < 3.0
    _assert_partition(mosaic, photos, canvas)
    _assert_partition(rows, photos, canvas)


def test_photo_library_import_orientation_alpha_cache_and_isolation(tmp_path: Path) -> None:
    sources = tmp_path / "中文相册"
    sources.mkdir()
    landscape = sources / "秋日.jpg"
    image = Image.new("RGB", (1600, 800), (210, 90, 35))
    exif = image.getexif()
    exif[274] = 6
    exif[36867] = "2025:11:03 09:08:07"
    image.save(landscape, quality=92, exif=exif)

    transparent = sources / "透明图层.png"
    rgba = Image.new("RGBA", (400, 600), (20, 70, 200, 0))
    for y in range(150, 500):
        for x in range(80, 330):
            rgba.putpixel((x, y), (20, 70, 200, 255))
    rgba.save(transparent)

    copy_path = sources / "重复副本.JPG"
    copy_path.write_bytes(landscape.read_bytes())
    unsupported = sources / "动画.gif"
    Image.new("RGB", (10, 10), "white").save(unsupported)
    broken = sources / "损坏.png"
    broken.write_bytes(b"not an image")

    cache_dir = tmp_path / "缓存"
    library = PhotoLibrary(cache_dir)
    result = library.import_paths(
        [landscape, transparent, unsupported, broken, copy_path, sources / "不存在.jpg"]
    )

    assert [photo["name"] for photo in result["photos"]] == ["秋日.jpg", "透明图层.png"]
    assert len(result["duplicates"]) == 1
    assert result["duplicates"][0]["id"] == result["duplicates"][0]["duplicateOf"]
    assert len(result["rejected"]) == 3
    assert {entry["reason"] for entry in result["rejected"]} == {
        "unsupported_format",
        "invalid_image",
        "not_found",
    }

    photos_by_name = {photo["name"]: photo for photo in result["photos"]}
    opaque = photos_by_name["秋日.jpg"]
    alpha = photos_by_name["透明图层.png"]
    required = {
        "id",
        "name",
        "path",
        "width",
        "height",
        "aspect",
        "warmth",
        "brightness",
        "saturation",
        "lab",
        "palette",
        "capturedAt",
        "hasAlpha",
        "thumbPath",
        "previewPath",
    }
    assert required <= opaque.keys()
    assert opaque["width"] == 800 and opaque["height"] == 1600
    assert opaque["aspect"] == pytest.approx(0.5)
    assert opaque["capturedAt"] == "2025-11-03T09:08:07"
    assert opaque["hasAlpha"] is False
    assert opaque["warmth"] > 0.3
    assert opaque["brightness"] > 0.3
    assert len(opaque["lab"]) == 3
    assert opaque["palette"] and all(re.fullmatch(r"#[0-9A-F]{6}", item) for item in opaque["palette"])
    assert opaque["id"].startswith("p_")
    assert opaque["thumbPath"].endswith(".jpg") and opaque["previewPath"].endswith(".jpg")
    with Image.open(opaque["thumbPath"]) as thumb:
        assert thumb.size == (96, 192)
    with Image.open(opaque["previewPath"]) as preview:
        assert preview.size == (640, 1280)

    assert alpha["hasAlpha"] is True
    assert alpha["width"] == 400 and alpha["height"] == 600
    assert alpha["capturedAt"] is None
    assert alpha["warmth"] < -0.2
    assert alpha["thumbPath"].endswith(".png") and alpha["previewPath"].endswith(".png")
    with Image.open(alpha["thumbPath"]) as thumb:
        assert thumb.mode == "RGBA"
        assert thumb.getchannel("A").getextrema()[0] == 0

    cached_paths = [
        Path(opaque["thumbPath"]),
        Path(opaque["previewPath"]),
        cache_dir / f"{opaque['id']}.json",
        Path(alpha["thumbPath"]),
        Path(alpha["previewPath"]),
    ]
    before = {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in cached_paths}
    second = library.import_paths([landscape, transparent])
    assert [item["id"] for item in second["photos"]] == [opaque["id"], alpha["id"]]
    for path in cached_paths:
        assert path.stat().st_mtime_ns == before[path][0]
        assert path.read_bytes() == before[path][1]

    third = library.import_paths([landscape])
    assert third["photos"][0]["id"] == opaque["id"]
