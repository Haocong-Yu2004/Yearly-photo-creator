"""Final poster compositor.

The compositor always reopens original photographs, applies EXIF orientation,
crops around the requested focal point, and resamples directly to the target
canvas resolution. Preview images are never used as export sources.
"""

from __future__ import annotations

from functools import lru_cache
import io
import math
import os
from pathlib import Path
import tempfile
from typing import Any, Callable, Mapping, Sequence

from PIL import Image, ImageColor, ImageCms, ImageOps, UnidentifiedImageError

from .year_art import render_year_layer


ProgressCallback = Callable[[float, str], Any]
CancelCallback = Callable[[], bool]
WarningCallback = Callable[[dict[str, Any]], Any]

SUPPORTED_LAYERS = {"full", "wall", "year"}
SUPPORTED_FORMATS = {"jpg", "jpeg", "png"}


class PhotoLoadError(RuntimeError):
    """A placement references a missing, unknown or undecodable photograph."""

    def __init__(
        self,
        message: str,
        *,
        path: str | os.PathLike[str] | None = None,
        photo_id: str | None = None,
        placement_index: int | None = None,
        cause: BaseException | None = None,
    ):
        super().__init__(message)
        self.path = os.fspath(path) if path is not None else None
        self.photo_id = photo_id
        self.placement_index = placement_index
        self.cause = cause


class RenderCancelled(RuntimeError):
    """Raised when ``cancel_callback`` requests an early stop."""


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _finite_float(value: Any, default: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _format_name(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text.startswith("."):
        text = text[1:]
    if text in {"jpg", "jpeg", "jpe"}:
        return "jpg"
    if text == "png":
        return "png"
    return text


def _resolve_format(
    *,
    fmt: str | None,
    format_alias: str | None,
    snapshot: Mapping[str, Any],
    layer: str,
    path: str | os.PathLike[str] | None = None,
) -> str:
    if fmt is not None and format_alias is not None:
        a = _format_name(fmt)
        b = _format_name(format_alias)
        if a != b:
            raise ValueError(f"fmt 与 format 冲突：{fmt!r} / {format_alias!r}")
    explicit = fmt if fmt is not None else format_alias
    if explicit is None and path is not None:
        suffix = Path(path).suffix.lower()
        if suffix in {".jpg", ".jpeg", ".png"}:
            explicit = suffix

    if explicit is None:
        if layer == "year":
            return "png"
        export_cfg = snapshot.get("export")
        if isinstance(export_cfg, Mapping):
            explicit = export_cfg.get("format")
    result = _format_name(explicit) or "jpg"
    if result not in {"jpg", "png"}:
        raise ValueError(f"不支持的输出格式 {result!r}，仅支持 JPG 或 PNG")
    if layer == "year" and result != "png":
        raise ValueError("layer='year' 是透明年份图层，只能输出 PNG")
    return result


def _normalize_output_size(
    snapshot: Mapping[str, Any], output_size: Any
) -> tuple[int, int]:
    canvas = snapshot.get("canvas")
    canvas_map = canvas if isinstance(canvas, Mapping) else {}
    base_w = int(canvas_map.get("width") or 4096)
    base_h = int(canvas_map.get("height") or base_w)
    if base_w <= 0 or base_h <= 0:
        raise ValueError("snapshot.canvas 的宽高必须是正整数")

    if output_size is None:
        size = (base_w, base_h)
    elif isinstance(output_size, Mapping):
        if output_size.get("width") is None or output_size.get("height") is None:
            raise ValueError("output_size 字典必须同时包含 width 和 height")
        size = (int(output_size["width"]), int(output_size["height"]))
    elif isinstance(output_size, Sequence) and not isinstance(
        output_size, (str, bytes, bytearray)
    ):
        if len(output_size) != 2:
            raise ValueError("output_size 必须是 (width, height)")
        size = (int(output_size[0]), int(output_size[1]))
    elif isinstance(output_size, (int, float)) and not isinstance(output_size, bool):
        long_edge = int(output_size)
        if long_edge <= 0:
            raise ValueError("output_size 必须为正数")
        if base_w >= base_h:
            size = (long_edge, max(1, int(round(long_edge * base_h / base_w))))
        else:
            size = (max(1, int(round(long_edge * base_w / base_h))), long_edge)
    else:
        raise ValueError("无法识别的 output_size")

    width, height = size
    if width <= 0 or height <= 0:
        raise ValueError("输出宽高必须为正整数")
    if width > 32768 or height > 32768:
        raise ValueError("输出宽高超出 32768 像素上限")
    return width, height


def _resolve_background(snapshot: Mapping[str, Any]) -> tuple[tuple[int, int, int], bool]:
    canvas = snapshot.get("canvas")
    canvas_map = canvas if isinstance(canvas, Mapping) else {}
    raw = snapshot.get("background", canvas_map.get("background", "#ffffff"))
    if raw is None:
        raw = "#ffffff"
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in {"transparent", "none", "clear"}:
            return (0, 0, 0), True
        try:
            rgb = ImageColor.getrgb(raw)
            return (int(rgb[0]), int(rgb[1]), int(rgb[2])), False
        except (ValueError, AttributeError):
            return (255, 255, 255), False
    if isinstance(raw, Sequence) and not isinstance(raw, (bytes, bytearray)):
        try:
            nums = [int(v) for v in raw[:3]]
        except (TypeError, ValueError):
            return (255, 255, 255), False
        if len(nums) == 3:
            return tuple(int(_clamp(v, 0, 255)) for v in nums), False  # type: ignore[return-value]
    return (255, 255, 255), False


def _check_cancel(cancel_callback: CancelCallback | None) -> None:
    if cancel_callback is not None:
        try:
            requested = cancel_callback()
        except TypeError:
            requested = cancel_callback()  # pragma: no cover - defensive for odd callables
        if requested:
            raise RenderCancelled("渲染已取消")


def _notify(callback: ProgressCallback | None, fraction: float, message: str) -> None:
    if callback is None:
        return
    value = _clamp(float(fraction), 0.0, 1.0)
    try:
        callback(value, message)
    except TypeError:
        # Also accept simple one-argument progress callbacks.
        callback(value)  # type: ignore[call-arg]


def _warn(
    warning: dict[str, Any],
    on_warning: WarningCallback | None,
    warnings_out: list[dict[str, Any]] | None,
) -> None:
    if warnings_out is not None:
        warnings_out.append(warning)
    if on_warning is not None:
        on_warning(warning)


try:
    _SRGB_DESTINATION = ImageCms.createProfile("sRGB")
except Exception:  # pragma: no cover - Pillow without LittleCMS
    _SRGB_DESTINATION = None


@lru_cache(maxsize=1)
def _srgb_icc_bytes() -> bytes | None:
    if _SRGB_DESTINATION is None:
        return None
    try:
        return ImageCms.ImageCmsProfile(_SRGB_DESTINATION).tobytes()
    except Exception:
        return None


def _to_srgb_rgb(image: Image.Image, icc_profile: bytes | None) -> Image.Image:
    rgb = image.convert("RGB")
    if not icc_profile or _SRGB_DESTINATION is None:
        return rgb
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(icc_profile))
        return ImageCms.profileToProfile(
            rgb,
            source,
            _SRGB_DESTINATION,
            outputMode="RGB",
        )
    except Exception:
        # Broken or unsupported embedded profiles fall back to Pillow's sRGB.
        return rgb


def _load_photo(path: str | os.PathLike[str]) -> Image.Image:
    source_path = Path(path)
    if not source_path.exists():
        raise PhotoLoadError(f"照片不存在：{source_path}", path=source_path)
    if not source_path.is_file():
        raise PhotoLoadError(f"照片路径不是文件：{source_path}", path=source_path)
    try:
        with Image.open(source_path) as opened:
            opened.load()
            icc = opened.info.get("icc_profile")
            has_alpha = (
                "A" in opened.getbands()
                or "transparency" in opened.info
                or opened.mode in {"RGBA", "LA", "PA"}
            )
            oriented = ImageOps.exif_transpose(opened)
            oriented.load()
            alpha = (
                oriented.convert("RGBA").getchannel("A") if has_alpha else None
            )
            rgb = _to_srgb_rgb(oriented, icc)
            if alpha is not None:
                rgba = rgb.convert("RGBA")
                rgba.putalpha(alpha)
                return rgba
            return rgb
    except PhotoLoadError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise PhotoLoadError(
            f"无法解码照片 {source_path}：{exc}",
            path=source_path,
            cause=exc,
        ) from exc


def _crop_fill(
    image: Image.Image,
    target_w: int,
    target_h: int,
    crop: Mapping[str, Any] | None,
) -> Image.Image:
    source_w, source_h = image.size
    if source_w <= 0 or source_h <= 0:
        raise PhotoLoadError("照片尺寸无效")
    crop_map = crop if isinstance(crop, Mapping) else {}
    zoom = max(1.0, _finite_float(crop_map.get("zoom"), 1.0))
    zoom = min(zoom, max(1.0, min(source_w, source_h) * 4.0))
    focus_x = _clamp(_finite_float(crop_map.get("x"), 0.5), 0.0, 1.0)
    focus_y = _clamp(_finite_float(crop_map.get("y"), 0.5), 0.0, 1.0)

    target_aspect = target_w / float(target_h)
    source_aspect = source_w / float(source_h)
    if source_aspect > target_aspect:
        base_h = float(source_h)
        base_w = base_h * target_aspect
    else:
        base_w = float(source_w)
        base_h = base_w / target_aspect
    crop_w = max(1e-6, base_w / zoom)
    crop_h = max(1e-6, base_h / zoom)
    left = _clamp(focus_x * source_w - crop_w / 2.0, 0.0, source_w - crop_w)
    top = _clamp(focus_y * source_h - crop_h / 2.0, 0.0, source_h - crop_h)
    box = (left, top, left + crop_w, top + crop_h)
    return image.resize(
        (target_w, target_h),
        resample=Image.Resampling.LANCZOS,
        box=box,
    )


def _encode_image(
    image: Image.Image,
    *,
    fmt: str,
    quality: int,
    keep_alpha: bool,
) -> bytes:
    buffer = io.BytesIO()
    icc = _srgb_icc_bytes()
    if fmt == "jpg":
        output = image.convert("RGB")
        q = int(_clamp(int(round(quality)), 1, 100))
        save_kwargs: dict[str, Any] = {
            "format": "JPEG",
            "quality": q,
            "optimize": False,
            "subsampling": 0 if q >= 90 else 2,
        }
        if icc:
            save_kwargs["icc_profile"] = icc
        output.save(buffer, **save_kwargs)
    else:
        output = image if keep_alpha and image.mode == "RGBA" else image.convert("RGB")
        save_kwargs = {"format": "PNG", "compress_level": 6, "optimize": False}
        if icc:
            save_kwargs["icc_profile"] = icc
        output.save(buffer, **save_kwargs)
    return buffer.getvalue()


def render_poster(
    snapshot: Mapping[str, Any],
    output_size: tuple[int, int] | int | Mapping[str, int] | None = None,
    layer: str = "full",
    quality: int = 95,
    *,
    fmt: str | None = None,
    format: str | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_callback: CancelCallback | None = None,
    strict_photos: bool = False,
    on_warning: WarningCallback | None = None,
    warnings_out: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render a poster snapshot and return encoded image bytes.

    Parameters
    ----------
    snapshot:
        Project snapshot following ``docs/ARCHITECTURE.md``.
    output_size:
        ``(width, height)``, a long-edge integer, or ``{"width", "height"}``.
        ``None`` uses ``snapshot.canvas`` dimensions.
    layer:
        ``"full"`` (wall then year), ``"wall"`` (photos/background only), or
        ``"year"`` (transparent RGBA year layer).
    quality:
        JPEG quality from 1 to 100.
    fmt / format:
        ``"jpg"`` or ``"png"``. When omitted, ``snapshot.export.format`` is
        used; the year layer defaults to PNG and rejects JPEG.
    progress_callback:
        Called as ``callback(fraction, message)`` with fraction in ``[0, 1]``.
    cancel_callback:
        Called between placements and rendering stages. A truthy result
        raises :class:`RenderCancelled`.
    strict_photos:
        Raise :class:`PhotoLoadError` on a missing/corrupt placement. By
        default the placement is left as background and a warning is emitted.

    Returns
    -------
    bytes
        Encoded JPEG (RGB) or PNG (RGB, or RGBA for transparent year layers).
    """

    if not isinstance(snapshot, Mapping):
        raise ValueError("snapshot 必须是字典")
    layer_name = str(layer or "full").strip().lower()
    if layer_name not in SUPPORTED_LAYERS:
        raise ValueError(f"不支持的 layer：{layer!r}")
    output_format = _resolve_format(
        fmt=fmt,
        format_alias=format,
        snapshot=snapshot,
        layer=layer_name,
    )
    width, height = _normalize_output_size(snapshot, output_size)
    background_rgb, transparent_bg = _resolve_background(snapshot)
    bg_alpha = 0 if transparent_bg else 255
    bg_rgba = (*background_rgb, bg_alpha)

    _notify(progress_callback, 0.0, "准备画布")
    _check_cancel(cancel_callback)

    if layer_name == "year":
        year_cfg = snapshot.get("year")
        if not isinstance(year_cfg, Mapping):
            raise ValueError("snapshot.year 缺失，无法输出年份图层")
        _notify(progress_callback, 0.12, "渲染年份")
        year_layer = render_year_layer(
            width,
            height,
            year_cfg,
            quality="export" if max(width, height) >= 2048 else "preview",
        )
        _check_cancel(cancel_callback)
        _notify(progress_callback, 0.82, "编码 PNG")
        data = _encode_image(year_layer, fmt="png", quality=quality, keep_alpha=True)
        _check_cancel(cancel_callback)
        _notify(progress_callback, 1.0, "完成")
        return data

    canvas = Image.new("RGBA", (width, height), bg_rgba)
    photos_raw = snapshot.get("photos")
    photos: list[Mapping[str, Any]] = (
        [p for p in photos_raw if isinstance(p, Mapping)]
        if isinstance(photos_raw, Sequence) and not isinstance(photos_raw, (str, bytes))
        else []
    )
    photo_by_id: dict[str, Mapping[str, Any]] = {
        str(photo.get("id")): photo for photo in photos if photo.get("id") is not None
    }
    placements_raw = snapshot.get("placements")
    placements: list[Any] = (
        list(placements_raw)
        if isinstance(placements_raw, Sequence)
        and not isinstance(placements_raw, (str, bytes, bytearray))
        else []
    )
    total = len(placements)
    for index, placement in enumerate(placements):
        _check_cancel(cancel_callback)
        fraction = 0.05 + (0.76 * index / max(1, total))
        _notify(progress_callback, fraction, f"合成照片 {index + 1}/{total}")
        if not isinstance(placement, Mapping):
            warning = {
                "placementIndex": index,
                "photoId": None,
                "path": None,
                "reason": "placement 不是字典",
            }
            _warn(warning, on_warning, warnings_out)
            if strict_photos:
                raise PhotoLoadError(warning["reason"], placement_index=index)
            continue

        photo_id = placement.get("photoId")
        photo = photo_by_id.get(str(photo_id)) if photo_id is not None else None
        if photo is None:
            reason = f"找不到 photoId={photo_id!r} 对应的照片记录"
            warning = {
                "placementIndex": index,
                "photoId": str(photo_id) if photo_id is not None else None,
                "path": None,
                "reason": reason,
            }
            _warn(warning, on_warning, warnings_out)
            if strict_photos:
                raise PhotoLoadError(reason, photo_id=warning["photoId"], placement_index=index)
            continue

        raw_path = photo.get("path")
        if not raw_path:
            reason = "照片记录缺少原图路径"
            warning = {
                "placementIndex": index,
                "photoId": str(photo_id),
                "path": None,
                "reason": reason,
            }
            _warn(warning, on_warning, warnings_out)
            if strict_photos:
                raise PhotoLoadError(reason, photo_id=str(photo_id), placement_index=index)
            continue

        try:
            x0 = int(round(_clamp(_finite_float(placement.get("x"), 0.0), 0.0, 1.0) * width))
            y0 = int(round(_clamp(_finite_float(placement.get("y"), 0.0), 0.0, 1.0) * height))
            x1 = int(
                round(
                    _clamp(
                        _finite_float(placement.get("x"), 0.0)
                        + _finite_float(placement.get("w"), 0.0),
                        0.0,
                        1.0,
                    )
                    * width
                )
            )
            y1 = int(
                round(
                    _clamp(
                        _finite_float(placement.get("y"), 0.0)
                        + _finite_float(placement.get("h"), 0.0),
                        0.0,
                        1.0,
                    )
                    * height
                )
            )
            x0 = max(0, min(width, x0))
            y0 = max(0, min(height, y0))
            x1 = max(0, min(width, x1))
            y1 = max(0, min(height, y1))
            target_w = x1 - x0
            target_h = y1 - y0
            if target_w <= 0 or target_h <= 0:
                continue

            image = _load_photo(raw_path)
            crop_cfg = placement.get("crop")
            patch = _crop_fill(
                image,
                target_w,
                target_h,
                crop_cfg if isinstance(crop_cfg, Mapping) else None,
            ).convert("RGBA")
            image.close()
            if not transparent_bg:
                patch = Image.alpha_composite(
                    Image.new("RGBA", (target_w, target_h), bg_rgba),
                    patch,
                )
            canvas.alpha_composite(patch, dest=(x0, y0))
        except PhotoLoadError as exc:
            exc.photo_id = str(photo_id)
            exc.placement_index = index
            warning = {
                "placementIndex": index,
                "photoId": str(photo_id),
                "path": exc.path or os.fspath(raw_path),
                "reason": str(exc),
            }
            _warn(warning, on_warning, warnings_out)
            if strict_photos:
                raise
            continue

    _notify(progress_callback, 0.84, "照片墙完成")
    _check_cancel(cancel_callback)

    if layer_name == "full":
        year_cfg = snapshot.get("year")
        if isinstance(year_cfg, Mapping):
            _notify(progress_callback, 0.87, "渲染年份")
            year_layer = render_year_layer(
                width,
                height,
                year_cfg,
                quality="export" if max(width, height) >= 2048 else "preview",
            )
            canvas.alpha_composite(year_layer, dest=(0, 0))
            year_layer.close()
        _check_cancel(cancel_callback)

    _notify(progress_callback, 0.94, "编码输出")
    keep_alpha = output_format == "png" and transparent_bg
    data = _encode_image(
        canvas,
        fmt=output_format,
        quality=quality,
        keep_alpha=keep_alpha,
    )
    canvas.close()
    _check_cancel(cancel_callback)
    _notify(progress_callback, 1.0, "完成")
    return data


def compose_poster_to_file(
    snapshot: Mapping[str, Any],
    path: str | os.PathLike[str],
    output_size: tuple[int, int] | int | Mapping[str, int] | None = None,
    layer: str = "full",
    quality: int = 95,
    *,
    fmt: str | None = None,
    format: str | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_callback: CancelCallback | None = None,
    strict_photos: bool = False,
    on_warning: WarningCallback | None = None,
    warnings_out: list[dict[str, Any]] | None = None,
) -> str:
    """Render and atomically replace ``path``; returns the final path string.

    Rendering completes in memory first. Bytes are written to a sibling
    temporary file, flushed to disk and moved into place with ``os.replace``.
    Existing output remains untouched on rendering failure or cancellation.
    """

    if not isinstance(snapshot, Mapping):
        raise ValueError("snapshot 必须是字典")
    layer_name = str(layer or "full").strip().lower()
    if layer_name not in SUPPORTED_LAYERS:
        raise ValueError(f"不支持的 layer：{layer!r}")
    target = Path(path).expanduser()
    output_format = _resolve_format(
        fmt=fmt,
        format_alias=format,
        snapshot=snapshot,
        layer=layer_name,
        path=target,
    )

    photos_raw = snapshot.get("photos")
    if isinstance(photos_raw, Sequence) and not isinstance(photos_raw, (str, bytes)):
        source_paths = {
            Path(str(photo.get("path"))).resolve()
            for photo in photos_raw
            if isinstance(photo, Mapping) and photo.get("path")
        }
        resolved_target = target.resolve()
        if resolved_target in source_paths:
            raise ValueError("导出位置不能覆盖原始照片")

    data = render_poster(
        snapshot,
        output_size=output_size,
        layer=layer_name,
        quality=quality,
        fmt=output_format,
        progress_callback=progress_callback,
        cancel_callback=cancel_callback,
        strict_photos=strict_photos,
        on_warning=on_warning,
        warnings_out=warnings_out,
    )
    _check_cancel(cancel_callback)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _check_cancel(cancel_callback)
        os.replace(tmp_path, target)
        _notify(progress_callback, 1.0, "已写入文件")
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        finally:
            raise
    return str(target)


__all__ = [
    "render_poster",
    "compose_poster_to_file",
    "PhotoLoadError",
    "RenderCancelled",
]

