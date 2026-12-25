from __future__ import annotations

import time
from copy import deepcopy
from pathlib import Path

import pytest
from PIL import Image

from yearly_photo.api import YearlyPhotoApi
from yearly_photo.presets import get_presets
from yearly_photo.server import ResourceRegistry


RESOURCES = Path(__file__).resolve().parents[1] / "resources"


def make_api(tmp_path: Path, *, registry: ResourceRegistry | None = None) -> YearlyPhotoApi:
    registry = registry or ResourceRegistry()
    return YearlyPhotoApi(
        resource_dir=RESOURCES,
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
        registry=registry,
        session="test-session",
        origin="http://127.0.0.1:9",
    )


def make_snapshot(api: YearlyPhotoApi, count: int = 8) -> dict:
    imported = api.load_demo(count)
    style = get_presets()[0]
    snapshot = {
        "version": 1,
        "name": "2026 年度摄影 / 测试",
        "canvas": {"width": 720, "height": 720, "aspect": "1:1"},
        "year": {
            "text": "2026",
            "x": 0.5,
            "y": 0.5,
            "width": 0.84,
            "height": 0.22,
            "styleId": style["id"],
            "opacity": 1,
            "style": style,
        },
        "layout": {"mode": "mosaic", "avoidYear": True, "colorOrder": "warm-cool", "reverse": False, "seed": 2026},
        "photos": imported["photos"],
        "placements": [],
        "export": {"format": "jpg", "quality": 92, "layer": "full", "longEdge": 720},
    }
    snapshot["placements"] = api.arrange(snapshot, 0)["placements"]
    return snapshot


def wait_job(api: YearlyPhotoApi, job_id: str, timeout: float = 30):
    end = time.time() + timeout
    while time.time() < end:
        status = api.export_status(job_id)
        if status.get("status") in {"done", "error", "cancelled"}:
            return status
        time.sleep(0.03)
    raise AssertionError(f"export job timed out: {api.export_status(job_id)}")


def test_bootstrap_presets_match_frontend_contract(tmp_path):
    api = make_api(tmp_path)
    boot = api.bootstrap()
    assert boot["presets"] == get_presets()
    assert [s["id"] for s in boot["presets"]] == [
        "classic",
        "minimal",
        "pure-white",
        "soft-round",
        "outline",
        "champagne",
        "retro-print",
        "digital-clock",
    ]
    assert boot["recentStyles"] == ["classic", "minimal", "pure-white", "soft-round"]
    assert boot["project"] is None
    assert boot["appVersion"] == "1.0.0"


def test_demo_import_urls_duplicates_and_bad_file(tmp_path):
    registry = ResourceRegistry()
    api = make_api(tmp_path, registry=registry)
    first = api.load_demo(8)
    assert len(first["photos"]) == 8
    assert not first["rejected"] and not first["duplicates"]
    for photo in first["photos"]:
        assert photo["thumbUrl"].startswith("http://127.0.0.1:9/res/test-session/")
        assert "token=test-session" in photo["thumbUrl"]
        assert "thumbPath" not in photo and "previewPath" not in photo
        assert registry.lookup(photo["id"], "thumb").is_file()
        assert registry.lookup(photo["id"], "preview").is_file()
    again = api.import_paths([first["photos"][0]["path"], first["photos"][0]["path"]])
    assert len(again["photos"]) == 1
    assert len(again["duplicates"]) == 1
    bad = tmp_path / "损坏的照片.jpg"
    bad.write_bytes(b"not an image")
    with_bad = api.import_paths([str(bad)])
    assert with_bad["photos"] == []
    assert with_bad["rejected"][0]["reason"] == "invalid_image"


def test_arrange_uses_actual_year_mask_and_complete_cover(tmp_path):
    api = make_api(tmp_path)
    snapshot = make_snapshot(api, 8)
    placements = snapshot["placements"]
    assert len(placements) == 8
    assert {p["photoId"] for p in placements} == {p["id"] for p in snapshot["photos"]}
    assert all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 and p["x"] + p["w"] <= 1 + 1e-9 and p["y"] + p["h"] <= 1 + 1e-9 for p in placements)
    assert abs(sum(p["w"] * p["h"] for p in placements) - 1.0) < 1e-6
    # Exact alpha mask changes the central partition compared with the coarse estimator.
    assert all("visible" in p and p["visible"] > 0 for p in placements)


def test_project_save_open_autosave_and_styles(tmp_path):
    api = make_api(tmp_path)
    snapshot = make_snapshot(api, 8)
    target = tmp_path / "年度总结-2026.yphoto"
    saved = api.save_project(snapshot, str(target))
    assert saved["cancelled"] is False and Path(saved["path"]) == target.resolve()
    opened = api.open_project(str(target))
    assert opened["cancelled"] is False
    project = opened["project"]
    assert project["name"] == snapshot["name"]
    assert len(project["photos"]) == len(snapshot["photos"])
    assert all(p["thumbUrl"].startswith("http://127.0.0.1:9/res/") for p in project["photos"])

    autosaved = api.autosave(snapshot)
    assert autosaved["ok"] is True
    assert api.bootstrap()["project"]["name"] == snapshot["name"]
    api.clear_autosave()
    assert api.bootstrap()["project"] is None

    style = deepcopy(get_presets()[0])
    style.pop("id")
    style["name"] = "我的蓝金"
    style["colors"] = ["#456789", "#f5d7a0"]
    styles = api.save_style(style)
    assert len(styles) == 1 and styles[0]["id"].startswith("custom-") and styles[0]["name"] == "我的蓝金"
    assert len(api.get_styles()["custom"]) == 1
    api.remember_style(styles[0]["id"])
    assert api.bootstrap()["recentStyles"][0] == styles[0]["id"]
    assert api.delete_style(styles[0]["id"]) == []


def test_export_jobs_full_png_years_and_cancel(tmp_path):
    api = make_api(tmp_path)
    snapshot = make_snapshot(api, 8)
    out_jpg = tmp_path / "海报.jpg"
    started = api.start_export(snapshot, {"format": "jpg", "quality": 90, "layer": "full", "longEdge": 720}, str(out_jpg))
    status = wait_job(api, started["jobId"])
    assert status["status"] == "done" and status["progress"] == 1
    assert out_jpg.read_bytes()[:2] == b"\xff\xd8"
    with Image.open(out_jpg) as image:
        assert image.size == (720, 720) and image.mode == "RGB"

    out_year = tmp_path / "仅年份.png"
    year_started = api.start_export(snapshot, {"format": "png", "layer": "year", "quality": 95}, str(out_year))
    assert wait_job(api, year_started["jobId"])["status"] == "done"
    with Image.open(out_year) as image:
        assert image.format == "PNG" and image.mode == "RGBA"
        alpha = image.getchannel("A")
        assert alpha.getextrema() == (0, 255)

    out_wall = tmp_path / "照片墙.png"
    wall_started = api.start_export(snapshot, {"format": "png", "layer": "wall", "quality": 95}, str(out_wall))
    assert wait_job(api, wall_started["jobId"])["status"] == "done"
    with Image.open(out_wall) as image:
        assert image.size == (720, 720) and image.mode == "RGB"

    # Save dialog cancellation returns a sentinel rather than starting a job.
    assert api.start_export(snapshot, {"format": "jpg"}, None) == {"cancelled": True}

    source = snapshot["photos"][0]["path"]
    with pytest.raises(ValueError):
        api.start_export(snapshot, {"format": "jpg"}, source)

    # A large job cancelled immediately must leave no target file behind.
    big = deepcopy(snapshot)
    big["canvas"].update(width=4096, height=4096)
    cancelled_out = tmp_path / "取消.jpg"
    large = api.start_export(big, {"format": "jpg", "quality": 95, "layer": "full", "longEdge": 4096}, str(cancelled_out))
    api.cancel_export(large["jobId"])
    cancelled_status = wait_job(api, large["jobId"])
    assert cancelled_status["status"] == "cancelled"
    assert not cancelled_out.exists()
