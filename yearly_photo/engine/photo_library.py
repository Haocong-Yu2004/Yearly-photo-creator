from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageOps


_SUPPORTED_SUFFIXES = {".jpg", ".jpeg", ".png"}
_CACHE_VERSION = 1
_RGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float32,
)
_WHITE_D65 = np.array([0.95047, 1.0, 1.08883], dtype=np.float32)


class PhotoLibrary:
    """Import photos, analyse their colour, and maintain a reusable cache."""

    def __init__(self, cache_dir: str | os.PathLike[str]):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()

    def import_paths(self, paths: Iterable[str | os.PathLike[str]]) -> dict[str, list[dict[str, Any]]]:
        if isinstance(paths, (str, os.PathLike)):
            path_items: list[str | os.PathLike[str]] = [paths]
        else:
            path_items = list(paths)

        photos: list[dict[str, Any]] = []
        rejected: list[dict[str, str]] = []
        duplicates: list[dict[str, str]] = []
        seen: dict[str, Path] = {}

        for raw_path in path_items:
            path = Path(raw_path).expanduser()
            display_path = path.as_posix()
            name = path.name
            try:
                resolved = path.resolve(strict=True)
            except (OSError, RuntimeError):
                rejected.append({"path": display_path, "name": name, "reason": "not_found"})
                continue

            if not resolved.is_file():
                rejected.append({"path": display_path, "name": name, "reason": "not_file"})
                continue
            if resolved.suffix.lower() not in _SUPPORTED_SUFFIXES:
                rejected.append(
                    {"path": resolved.as_posix(), "name": name, "reason": "unsupported_format"}
                )
                continue

            try:
                photo_id = _fingerprint(resolved)
            except OSError:
                rejected.append(
                    {"path": resolved.as_posix(), "name": name, "reason": "unreadable"}
                )
                continue

            if photo_id in seen:
                duplicates.append(
                    {
                        "id": photo_id,
                        "duplicateOf": photo_id,
                        "path": resolved.as_posix(),
                        "name": name,
                    }
                )
                continue

            seen[photo_id] = resolved
            try:
                cached = self._load_cached(photo_id, resolved)
                if cached is not None:
                    photos.append(_with_source_fields(cached, photo_id, name, resolved))
                    continue

                metadata = self._analyse_and_cache(photo_id, resolved)
                photos.append(_with_source_fields(metadata, photo_id, name, resolved))
            except Exception:
                # One malformed or unreadable image must never abort a batch import.
                rejected.append(
                    {"path": resolved.as_posix(), "name": name, "reason": "invalid_image"}
                )

        return {"photos": photos, "rejected": rejected, "duplicates": duplicates}

    def _meta_path(self, photo_id: str) -> Path:
        return self.cache_dir / f"{photo_id}.json"

    def _cache_asset_path(self, photo_id: str, kind: str, extension: str) -> Path:
        return self.cache_dir / f"{photo_id}.{kind}{extension}"

    def _load_cached(self, photo_id: str, source: Path) -> dict[str, Any] | None:
        meta_path = self._meta_path(photo_id)
        if not meta_path.is_file():
            return None
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            if (
                metadata.get("cacheVersion") != _CACHE_VERSION
                or metadata.get("id") != photo_id
                or metadata.get("format") not in {"jpg", "png"}
            ):
                return None

            thumb = self.cache_dir / metadata["thumbFile"]
            preview = self.cache_dir / metadata["previewFile"]
            if not thumb.is_file() or not preview.is_file():
                return None

            required = (
                "width",
                "height",
                "aspect",
                "warmth",
                "brightness",
                "saturation",
                "lab",
                "palette",
                "hasAlpha",
                "capturedAt",
                "sourceMtimeNs",
                "sourceSize",
            )
            if any(key not in metadata for key in required):
                return None
            # A matching content fingerprint is authoritative; the extra source
            # fields let us cheaply recognise an externally overwritten cache.
            stat = source.stat()
            if (
                int(metadata["sourceMtimeNs"]) != stat.st_mtime_ns
                or int(metadata["sourceSize"]) != stat.st_size
            ):
                return None
            return _with_cache_paths(metadata, self.cache_dir)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            return None

    def _analyse_and_cache(self, photo_id: str, source: Path) -> dict[str, Any]:
        stat = source.stat()
        with Image.open(source) as opened:
            if opened.format not in {"JPEG", "PNG"}:
                raise ValueError("Unsupported decoded image format")

            captured_at = _extract_captured_at(opened.getexif())
            has_alpha = _has_alpha(opened)
            try:
                oriented = ImageOps.exif_transpose(opened)
            except Exception:
                oriented = opened.copy()
            oriented.load()

            if has_alpha:
                image = oriented.convert("RGBA")
            else:
                image = oriented.convert("RGB")

        width, height = image.size
        if width <= 0 or height <= 0:
            raise ValueError("Image has invalid dimensions")

        extension = ".png" if has_alpha else ".jpg"
        format_name = "png" if has_alpha else "jpg"
        thumb_rel = f"{photo_id}.thumb{extension}"
        preview_rel = f"{photo_id}.preview{extension}"
        thumb_path = self.cache_dir / thumb_rel
        preview_path = self.cache_dir / preview_rel

        with self._write_lock:
            if not thumb_path.is_file():
                _save_resized(image, thumb_path, 192, format_name, quality=86)
            if not preview_path.is_file():
                _save_resized(image, preview_path, 1280, format_name, quality=90)

        analysis = _resize_copy(image, 320)
        lab, warmth, brightness, saturation = _analyse_colour(analysis, has_alpha)
        palette = _extract_palette(analysis, has_alpha)

        metadata: dict[str, Any] = {
            "cacheVersion": _CACHE_VERSION,
            "id": photo_id,
            "width": width,
            "height": height,
            "aspect": width / height,
            "warmth": round(warmth, 6),
            "brightness": round(brightness, 6),
            "saturation": round(saturation, 6),
            "lab": [round(float(value), 4) for value in lab],
            "palette": palette,
            "capturedAt": captured_at,
            "hasAlpha": bool(has_alpha),
            "format": format_name,
            "thumbFile": thumb_rel,
            "previewFile": preview_rel,
            "sourceMtimeNs": stat.st_mtime_ns,
            "sourceSize": stat.st_size,
        }
        payload = json.dumps(metadata, ensure_ascii=False, indent=2).encode("utf-8")
        _atomic_write(self._meta_path(photo_id), payload)
        return _with_cache_paths(metadata, self.cache_dir)


def _with_source_fields(
    metadata: dict[str, Any], photo_id: str, name: str, source: Path
) -> dict[str, Any]:
    return {
        "id": photo_id,
        "name": name,
        "path": source.as_posix(),
        "width": int(metadata["width"]),
        "height": int(metadata["height"]),
        "aspect": float(metadata["aspect"]),
        "warmth": float(metadata["warmth"]),
        "brightness": float(metadata["brightness"]),
        "saturation": float(metadata["saturation"]),
        "lab": list(metadata["lab"]),
        "palette": list(metadata["palette"]),
        "capturedAt": metadata["capturedAt"],
        "hasAlpha": bool(metadata["hasAlpha"]),
        "thumbPath": metadata["thumbPath"],
        "previewPath": metadata["previewPath"],
    }


def _with_cache_paths(metadata: dict[str, Any], cache_dir: Path) -> dict[str, Any]:
    result = dict(metadata)
    result["thumbPath"] = (cache_dir / metadata["thumbFile"]).resolve().as_posix()
    result["previewPath"] = (cache_dir / metadata["previewFile"]).resolve().as_posix()
    return result


def _fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"p_{digest.hexdigest()[:32]}"


def _has_alpha(image: Image.Image) -> bool:
    if image.mode in {"RGBA", "LA", "PA", "RGBa", "La"}:
        return True
    return "transparency" in image.info


def _extract_captured_at(exif: Any) -> str | None:
    if not exif:
        return None
    value = exif.get(36867)
    if not value:
        try:
            nested = exif.get_ifd(34665)
            if nested:
                value = nested.get(36867)
        except (KeyError, TypeError, ValueError):
            value = None
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    if not value:
        return None
    text = str(value).strip().strip("\x00")
    for pattern in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text[:19], pattern).isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def _resize_copy(image: Image.Image, max_edge: int) -> Image.Image:
    copy = image.copy()
    copy.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS, reducing_gap=2.0)
    return copy


def _save_resized(
    image: Image.Image, destination: Path, max_edge: int, format_name: str, quality: int
) -> None:
    resized = _resize_copy(image, max_edge)
    destination.parent.mkdir(parents=True, exist_ok=True)
    suffix = ".tmp"
    temporary = destination.with_name(f".{destination.stem}.{os.getpid()}.{threading.get_ident()}{suffix}")
    try:
        if format_name == "png":
            resized.save(temporary, format="PNG", optimize=True)
        else:
            if resized.mode != "RGB":
                resized = resized.convert("RGB")
            resized.save(
                temporary,
                format="JPEG",
                quality=quality,
                optimize=True,
                progressive=True,
                subsampling=1,
            )
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def _atomic_write(destination: Path, data: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(
        f".{destination.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    )
    try:
        temporary.write_bytes(data)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def _analyse_colour(image: Image.Image, has_alpha: bool) -> tuple[list[float], float, float, float]:
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32)
    rgb = rgba[..., :3] / 255.0
    weights = rgba[..., 3] / 255.0 if has_alpha else np.ones(rgba.shape[:2], dtype=np.float32)
    total_weight = float(weights.sum())
    if total_weight <= 1e-6:
        return [0.0, 0.0, 0.0], 0.0, 0.0, 0.0

    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    xyz = linear @ _RGB_TO_XYZ.T / _WHITE_D65
    epsilon = 216.0 / 24389.0
    kappa = 24389.0 / 27.0

    fxyz = np.where(xyz > epsilon, np.cbrt(xyz), (kappa * xyz + 16.0) / 116.0)
    lightness = 116.0 * fxyz[..., 1] - 16.0
    a_channel = 500.0 * (fxyz[..., 0] - fxyz[..., 1])
    b_channel = 200.0 * (fxyz[..., 1] - fxyz[..., 2])

    lab = np.stack((lightness, a_channel, b_channel), axis=-1)
    mean_lab = np.average(lab.reshape(-1, 3), axis=0, weights=weights.reshape(-1))
    chroma = np.sqrt(a_channel * a_channel + b_channel * b_channel)
    mean_chroma = float(np.average(chroma.reshape(-1), weights=weights.reshape(-1)))

    warmth = float(np.clip((0.65 * mean_lab[2] + 0.35 * mean_lab[1]) / 55.0, -1.0, 1.0))
    brightness = float(np.clip(mean_lab[0] / 100.0, 0.0, 1.0))
    saturation = float(np.clip(mean_chroma / 110.0, 0.0, 1.0))
    return mean_lab.tolist(), warmth, brightness, saturation


def _extract_palette(image: Image.Image, has_alpha: bool, size: int = 5) -> list[str]:
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32)
    pixels = rgba.reshape(-1, 4)
    if has_alpha:
        valid = pixels[:, 3] >= 8.0
        pixels = pixels[valid]
    if len(pixels) == 0:
        return ["#000000"]

    if len(pixels) > 4096:
        indices = np.linspace(0, len(pixels) - 1, 4096, dtype=np.int64)
        pixels = pixels[indices]

    colours = pixels[:, :3]
    weights = pixels[:, 3] / 255.0 if has_alpha else np.ones(len(pixels), dtype=np.float32)
    if float(weights.sum()) <= 1e-6:
        return ["#000000"]

    k = min(size, len(colours))
    mean_colour = np.average(colours, axis=0, weights=weights)
    centres = [mean_colour]
    while len(centres) < k:
        centre_array = np.asarray(centres, dtype=np.float32)
        distances = np.min(
            np.sum((colours[:, None, :] - centre_array[None, :, :]) ** 2, axis=2), axis=1
        )
        score = distances * weights
        index = int(np.argmax(score))
        if float(score[index]) <= 1e-3:
            break
        centres.append(colours[index].copy())

    centre_array = np.asarray(centres, dtype=np.float32)
    for _ in range(10):
        distances = np.sum((colours[:, None, :] - centre_array[None, :, :]) ** 2, axis=2)
        labels = np.argmin(distances, axis=1)
        updated = centre_array.copy()
        for idx in range(len(centre_array)):
            members = labels == idx
            weight_sum = float(weights[members].sum())
            if weight_sum > 1e-6:
                updated[idx] = np.average(colours[members], axis=0, weights=weights[members])
        if np.allclose(updated, centre_array, atol=0.05, rtol=0.0):
            centre_array = updated
            break
        centre_array = updated

    distances = np.sum((colours[:, None, :] - centre_array[None, :, :]) ** 2, axis=2)
    labels = np.argmin(distances, axis=1)
    counts = np.array([weights[labels == idx].sum() for idx in range(len(centre_array))])
    order = np.argsort(-counts, kind="stable")
    palette: list[str] = []
    for idx in order:
        rgb = np.clip(np.rint(centre_array[idx]), 0, 255).astype(np.uint8)
        hex_colour = f"#{int(rgb[0]):02X}{int(rgb[1]):02X}{int(rgb[2]):02X}"
        if hex_colour not in palette:
            palette.append(hex_colour)
        if len(palette) >= size:
            break
    return palette or ["#000000"]
