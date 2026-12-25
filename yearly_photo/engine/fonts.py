"""Font discovery for the year renderer.

The renderer prefers the redistribution-friendly fonts in ``resources/fonts``
and falls back to common Windows typefaces when a font file is unavailable.
"""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import Iterable

from PIL import ImageFont


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FONT_DIR = PROJECT_ROOT / "resources" / "fonts"

FONT_FILES: dict[str, tuple[str, ...]] = {
    "sans": ("ArchivoBlack-Regular.ttf", "ArchivoBlack.ttf"),
    "serif": ("PlayfairDisplay.ttf", "PlayfairDisplay-Regular.ttf"),
    "slab": ("AlfaSlabOne-Regular.ttf", "AlfaSlabOne.ttf"),
    "rounded": ("Fredoka.ttf", "Fredoka-SemiBold.ttf"),
}

SYSTEM_FALLBACKS: dict[str, tuple[str, ...]] = {
    "sans": (
        "arialbd.ttf",
        "segoeuib.ttf",
        "msyhbd.ttc",
        "DejaVuSans-Bold.ttf",
    ),
    "serif": (
        "georgiab.ttf",
        "timesbd.ttf",
        "simsun.ttc",
        "DejaVuSerif-Bold.ttf",
    ),
    "slab": (
        "georgiab.ttf",
        "rockwell.ttf",
        "timesbd.ttf",
        "DejaVuSerif-Bold.ttf",
    ),
    "rounded": (
        "segoeuib.ttf",
        "arialbd.ttf",
        "msyhbd.ttc",
        "DejaVuSans-Bold.ttf",
    ),
}


def _existing_candidates(
    names: Iterable[str], *, directory: Path | None = None
) -> str | None:
    """Return the first existing font path or directly loadable family name."""

    for name in names:
        path = Path(name)
        if not path.is_absolute() and directory is not None:
            path = directory / name
        if path.is_file():
            return str(path)

    # Pillow also searches its own font directories by family/file name.
    for name in names:
        if Path(name).suffix.lower() in {".ttf", ".ttc", ".otf"}:
            try:
                ImageFont.truetype(name, 12)
            except OSError:
                continue
            return name
    return None


@lru_cache(maxsize=32)
def resolve_font_path(
    glyph: str,
    *,
    font_dir: str | os.PathLike[str] | None = None,
) -> str | None:
    """Find a font file for ``glyph``.

    Returns an absolute path when possible, otherwise a Pillow-loadable family
    name, or ``None`` if no fallback exists on the host.
    """

    key = str(glyph).strip().lower()
    if key not in FONT_FILES:
        key = "sans"

    directories: list[Path] = []
    if font_dir is not None:
        directories.append(Path(font_dir))
    directories.append(DEFAULT_FONT_DIR)

    for directory in directories:
        found = _existing_candidates(FONT_FILES[key], directory=directory)
        if found:
            return str(Path(found).resolve()) if Path(found).is_file() else found

    found = _existing_candidates(SYSTEM_FALLBACKS[key])
    if found:
        return found

    # Last resort: Pillow's bundled DejaVu font, present in most Pillow builds.
    return _existing_candidates(("DejaVuSans-Bold.ttf", "DejaVuSans.ttf"))


def load_font(
    glyph: str,
    size: int,
    *,
    font_dir: str | os.PathLike[str] | None = None,
) -> ImageFont.FreeTypeFont:
    """Load the preferred font for ``glyph`` at ``size`` pixels."""

    size = max(1, int(round(size)))
    font_path = resolve_font_path(glyph, font_dir=font_dir)
    if font_path is None:
        raise RuntimeError(f"无法为字形 {glyph!r} 找到可用字体")
    try:
        return ImageFont.truetype(font_path, size=size)
    except OSError as exc:
        raise RuntimeError(f"无法加载字体 {font_path!r}: {exc}") from exc

