"""pywebview bridge: files, projects, styles and background exports."""

from __future__ import annotations

import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import __version__
from .demo_gallery import generate_demo_gallery
from .presets import get_presets
from .server import ResourceRegistry

SUPPORTED_IMAGES = {".jpg", ".jpeg", ".png"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_name(value: str, fallback="Yearly Photo") -> str:
    value = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(value or "")).strip(" .")
    return value[:70] or fallback


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class YearlyPhotoApi:
    """The object pywebview exposes as ``window.pywebview.api``."""

    def __init__(
        self,
        *,
        resource_dir: str | Path,
        cache_dir: str | Path,
        state_dir: str | Path,
        registry: ResourceRegistry | None = None,
        session: str = "",
        origin: str = "",
    ) -> None:
        self.resource_dir = Path(resource_dir).resolve()
        self.cache_dir = Path(cache_dir).resolve()
        self.state_dir = Path(state_dir).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.registry = registry or ResourceRegistry()
        self.session = session
        self.origin = origin
        self._window = None
        self._dialog_lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._jobs_lock = threading.RLock()
        self._styles_lock = threading.RLock()
        self._styles_file = self.state_dir / "styles.json"
        self._autosave_file = self.state_dir / "autosave.yphoto"
        from .engine.photo_library import PhotoLibrary

        self.library = PhotoLibrary(str(self.cache_dir))

    # ------------------------------------------------------------------ setup
    def bind(self, *, session: str, origin: str) -> None:
        self.session = session
        self.origin = origin

    def attach_window(self, window) -> None:
        self._window = window

    def _url(self, photo_id: str, kind: str) -> str:
        safe = quote(str(photo_id), safe="-_")
        return f"{self.origin}/res/{quote(self.session, safe='')}/{safe}/{kind}?token={quote(self.session, safe='')}"

    def _cache_asset(self, photo_id: str, kind: str) -> Path | None:
        """Find a cached derivative without trusting any client-supplied path."""
        suffixes = (".jpg", ".jpeg", ".png", ".webp")
        candidates = [
            self.cache_dir / f"{photo_id}_{kind}{suffix}" for suffix in suffixes
        ] + [
            self.cache_dir / f"{photo_id}.{kind}{suffix}" for suffix in suffixes
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return None

    def _decorate_photo(self, photo: dict) -> dict:
        item = {k: v for k, v in dict(photo).items() if k not in {"_internal"}}
        pid = str(item["id"])
        explicit_thumb = item.get("thumbPath") or item.get("thumb_path")
        explicit_preview = item.get("previewPath") or item.get("preview_path")
        thumb = Path(explicit_thumb) if explicit_thumb else self._cache_asset(pid, "thumb")
        preview = Path(explicit_preview) if explicit_preview else self._cache_asset(pid, "preview")
        if thumb and thumb.is_file():
            self.registry.register(pid, "thumb", thumb)
            item["thumbUrl"] = self._url(pid, "thumb")
        else:
            item["thumbUrl"] = ""
        if preview and preview.is_file():
            self.registry.register(pid, "preview", preview)
            item["previewUrl"] = self._url(pid, "preview")
        else:
            item["previewUrl"] = item.get("thumbUrl", "")
        item.pop("thumbPath", None)
        item.pop("previewPath", None)
        item.pop("thumb_path", None)
        item.pop("preview_path", None)
        return item

    def bootstrap(self) -> dict:
        preset = get_presets()
        custom = self._load_custom_styles()
        preferences = self._load_preferences()
        recent_ids = preferences.get("recentStyleIds", [])
        all_styles = preset + custom
        by_id = {s["id"]: s for s in all_styles}
        recent = [i for i in recent_ids if i in by_id][:8]
        if not recent:
            recent = [style["id"] for style in preset[:4]]
        project = None
        try:
            if self._autosave_file.is_file():
                project = self._read_project(self._autosave_file).get("project")
                project = self._hydrate_project(project).get("project")
        except Exception:
            project = None
        return {
            "session": self.session,
            "origin": self.origin,
            "token": self.session,
            "appVersion": __version__,
            "presets": preset,
            "customStyles": custom,
            "recentStyles": recent,
            "styleUsage": preferences.get("styleUsage", {}),
            "project": project,
        }

    # -------------------------------------------------------------- importing
    def _dialog(self, kind: str, **kwargs):
        if self._window is None:
            return None
        if not self._dialog_lock.acquire(blocking=False):
            raise RuntimeError("文件选择窗口已打开")
        try:
            import webview

            return self._window.create_file_dialog(kind, **kwargs)
        finally:
            self._dialog_lock.release()

    def import_paths(self, paths: list[str]) -> dict:
        cleaned = [os.path.abspath(os.fspath(p)) for p in (paths or []) if p]
        result = self.library.import_paths(cleaned)
        photos = [self._decorate_photo(p) for p in result.get("photos", [])]
        return {
            "cancelled": False,
            "photos": photos,
            "rejected": result.get("rejected", []),
            "duplicates": result.get("duplicates", []),
        }

    def pick_photos(self) -> dict:
        try:
            import webview

            selected = self._dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                file_types=("图片文件 (*.jpg;*.jpeg;*.png)", "所有文件 (*.*)"),
            )
        except Exception as exc:
            return {"cancelled": False, "photos": [], "rejected": [{"name": "", "reason": str(exc), "path": ""}], "duplicates": []}
        if not selected:
            return {"cancelled": True, "photos": [], "rejected": [], "duplicates": []}
        if isinstance(selected, (str, os.PathLike)):
            selected = [selected]
        return self.import_paths([str(p) for p in selected])

    def pick_folder(self) -> dict:
        try:
            import webview

            selected = self._dialog(webview.FileDialog.FOLDER, allow_multiple=False)
        except Exception as exc:
            return {"cancelled": False, "photos": [], "rejected": [{"name": "", "reason": str(exc), "path": ""}], "duplicates": []}
        if not selected:
            return {"cancelled": True, "photos": [], "rejected": [], "duplicates": []}
        folder = Path(selected[0] if not isinstance(selected, (str, os.PathLike)) else selected)
        paths: list[str] = []
        try:
            for base, dirs, files in os.walk(folder):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for name in sorted(files):
                    if Path(name).suffix.lower() in SUPPORTED_IMAGES:
                        paths.append(os.path.join(base, name))
        except OSError as exc:
            return {"cancelled": False, "photos": [], "rejected": [{"name": folder.name, "path": str(folder), "reason": str(exc)}], "duplicates": []}
        if not paths:
            return {"cancelled": False, "photos": [], "rejected": [{"name": folder.name, "path": str(folder), "reason": "文件夹内没有 JPG 或 PNG 照片"}], "duplicates": []}
        return self.import_paths(paths)

    def load_demo(self, count: int = 61) -> dict:
        count = max(1, min(300, int(count)))
        bundled = sorted((self.resource_dir / "demo_photos").glob("demo-*.jpg"))
        if len(bundled) >= count:
            paths = [str(path) for path in bundled[:count]]
        else:
            paths = generate_demo_gallery(self.state_dir / "demo_photos", count)
        return self.import_paths(paths)

    # ---------------------------------------------------------------- layout
    def arrange(self, snapshot: dict, variant: int = 0) -> dict:
        from .engine.layout import arrange

        options = dict(snapshot.get("layout") or {})
        options["variant"] = int(variant if variant is not None else options.get("variant", 0))
        photos = snapshot.get("photos") or []
        if not photos:
            return {"placements": [], "metrics": {"count": 0, "avgCrop": 0, "maxCrop": 0, "fullyHidden": 0, "visibleCount": 0}}
        canvas = snapshot.get("canvas") or {"width": 4096, "height": 4096}
        if options.get("avoidYear", True):
            try:
                from .engine.year_art import make_mask_probe

                cw = max(1, int(canvas.get("width") or 4096))
                ch = max(1, int(canvas.get("height") or cw))
                probe_width = 640
                options["mask_probe"] = make_mask_probe(snapshot.get("year"), width=probe_width, height=max(160, round(probe_width * ch / cw)))
            except Exception:
                # The layout engine has a conservative estimate as a fallback.
                options.pop("mask_probe", None)
        return arrange(photos=photos, canvas=canvas, year=snapshot.get("year"), options=options)

    # ---------------------------------------------------------------- styles
    def _load_preferences(self) -> dict:
        try:
            return json.loads((self.state_dir / "preferences.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_preferences(self, data: dict) -> None:
        _atomic_write(self.state_dir / "preferences.json", json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

    def _load_custom_styles(self) -> list[dict]:
        with self._styles_lock:
            try:
                payload = json.loads(self._styles_file.read_text(encoding="utf-8"))
                return payload if isinstance(payload, list) else payload.get("styles", [])
            except Exception:
                return []

    def _save_custom_styles(self, styles: list[dict]) -> None:
        with self._styles_lock:
            _atomic_write(self._styles_file, json.dumps(styles, ensure_ascii=False, indent=2).encode("utf-8"))

    def get_styles(self) -> dict:
        return {"presets": get_presets(), "custom": self._load_custom_styles(), "recentStyles": get_presets()[:4]}

    def remember_style(self, style_id: str) -> dict:
        prefs = self._load_preferences()
        recent = [str(x) for x in prefs.get("recentStyleIds", []) if str(x) != str(style_id)]
        prefs["recentStyleIds"] = [str(style_id)] + recent
        prefs["recentStyleIds"] = prefs["recentStyleIds"][:8]
        self._save_preferences(prefs)
        return {"ok": True}

    def save_style(self, style: dict) -> dict:
        if not isinstance(style, dict) or not style.get("name"):
            raise ValueError("样式名称不能为空")
        item = deepcopy(style)
        old_id = str(item.get("id", ""))
        if not old_id.startswith("custom-"):
            item["id"] = "custom-" + uuid.uuid4().hex[:10]
        item["builtIn"] = False
        item["savedAt"] = _utc_now()
        styles = self._load_custom_styles()
        for index, existing in enumerate(styles):
            if existing.get("id") == item["id"]:
                styles[index] = item
                break
        else:
            styles.append(item)
        self._save_custom_styles(styles)
        return styles

    def delete_style(self, style_id: str) -> dict:
        if not str(style_id).startswith("custom-"):
            raise ValueError("内置样式不能删除")
        styles = [s for s in self._load_custom_styles() if s.get("id") != style_id]
        self._save_custom_styles(styles)
        return styles

    # --------------------------------------------------------------- projects
    def _project_dialog_save(self, snapshot: dict) -> str | None:
        default = _safe_name(str(snapshot.get("name") or "年度摄影")) + ".yphoto"
        try:
            import webview

            selected = self._dialog(
                webview.FileDialog.SAVE,
                save_filename=default,
                file_types=("Yearly Photo 工程 (*.yphoto)",),
            )
        except Exception:
            return None
        if not selected:
            return None
        path = str(selected[0] if not isinstance(selected, (str, os.PathLike)) else selected)
        if not path.lower().endswith(".yphoto"):
            path += ".yphoto"
        return path

    def save_project(self, snapshot: dict, path: str | None = None) -> dict:
        if not isinstance(snapshot, dict):
            raise ValueError("工程快照无效")
        if not path:
            path = self._project_dialog_save(snapshot)
        if not path:
            return {"cancelled": True}
        target = Path(path).resolve()
        payload = {"format": "yearly-photo-project", "version": 1, "savedAt": _utc_now(), "appVersion": __version__, "project": snapshot}
        _atomic_write(target, json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        return {"cancelled": False, "path": str(target), "savedAt": payload["savedAt"]}

    def autosave(self, snapshot: dict) -> dict:
        if not isinstance(snapshot, dict):
            return {"ok": False}
        payload = {"format": "yearly-photo-project", "version": 1, "savedAt": _utc_now(), "appVersion": __version__, "project": snapshot, "autosave": True}
        try:
            _atomic_write(self._autosave_file, json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            return {"ok": True, "savedAt": payload["savedAt"]}
        except OSError:
            return {"ok": False}

    def clear_autosave(self) -> dict:
        try:
            self._autosave_file.unlink(missing_ok=True)
        except OSError:
            pass
        return {"ok": True}

    def _read_project(self, path: str | Path) -> dict:
        target = Path(path).resolve()
        if target.suffix.lower() != ".yphoto":
            raise ValueError("请选择 .yphoto 工程文件")
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("format") != "yearly-photo-project":
            raise ValueError("这不是有效的 Yearly Photo 工程文件")
        if int(raw.get("version", 0)) > 1:
            raise ValueError("该工程由更新版本的软件创建")
        project = raw.get("project")
        if not isinstance(project, dict):
            raise ValueError("工程内容不完整")
        return {"project": project, "path": str(target), "savedAt": raw.get("savedAt")}

    def _hydrate_project(self, project: dict) -> dict:
        project = deepcopy(project)
        warnings: list[str] = []
        photos = []
        changed_ids: dict[str, str] = {}
        for photo in project.get("photos") or []:
            item = dict(photo)
            pid = str(item.get("id"))
            original = Path(str(item.get("path") or ""))
            need_import = not (self._cache_asset(pid, "thumb") and self._cache_asset(pid, "preview"))
            if need_import and original.is_file():
                try:
                    result = self.library.import_paths([str(original)])
                    imported = result.get("photos", [])
                    if imported:
                        new = imported[0]
                        changed_ids[pid] = str(new["id"])
                        item.update({k: v for k, v in new.items() if k not in {"thumbPath", "previewPath", "thumb_path", "preview_path"}})
                        pid = str(item["id"])
                except Exception as exc:
                    warnings.append(f"{item.get('name', original.name)}：{exc}")
            if original.is_file():
                item["missing"] = False
            else:
                item["missing"] = True
                warnings.append(f"找不到原图：{item.get('name', original.name)}")
                # Register whatever derivative still exists in cache so the editor stays useful.
                pid_for_cache = next((old for old, new in changed_ids.items() if new == pid), pid)
                if not self._cache_asset(pid_for_cache, "thumb") and self._cache_asset(pid, "thumb") is None:
                    pass
            photos.append(self._decorate_photo(item))
        project["photos"] = photos
        if changed_ids:
            for placement in project.get("placements") or []:
                if str(placement.get("photoId")) in changed_ids:
                    placement["photoId"] = changed_ids[str(placement["photoId"])]
        return {"project": project, "warnings": warnings}

    def open_project(self, path: str | None = None) -> dict:
        if not path:
            try:
                import webview

                selected = self._dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=("Yearly Photo 工程 (*.yphoto)",))
            except Exception as exc:
                return {"cancelled": False, "error": str(exc)}
            if not selected:
                return {"cancelled": True}
            path = str(selected[0] if not isinstance(selected, (str, os.PathLike)) else selected)
        try:
            raw = self._read_project(path)
            hydrated = self._hydrate_project(raw["project"])
            return {"cancelled": False, "project": hydrated["project"], "warnings": hydrated["warnings"], "path": raw["path"], "savedAt": raw["savedAt"]}
        except Exception as exc:
            return {"cancelled": False, "error": str(exc)}

    def relocate_project(self, project: dict) -> dict:
        """Let the user choose replacement originals for photos whose paths moved."""
        try:
            import webview

            selected = self._dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                file_types=("图片文件 (*.jpg;*.jpeg;*.png)",),
            )
        except Exception as exc:
            return {"cancelled": False, "error": str(exc), "project": project}
        if not selected:
            return {"cancelled": True, "project": project}
        if isinstance(selected, (str, os.PathLike)):
            selected = [selected]
        result = self.import_paths([str(p) for p in selected])
        imported = result.get("photos", [])
        by_name: dict[str, list[dict]] = {}
        for item in imported:
            by_name.setdefault(str(item.get("name", "")).casefold(), []).append(item)
        updated = deepcopy(project)
        old_to_new: dict[str, str] = {}
        for index, photo in enumerate(updated.get("photos") or []):
            candidates = by_name.get(str(photo.get("name", "")).casefold(), [])
            if candidates:
                replacement = candidates.pop(0)
                old = str(photo.get("id"))
                old_to_new[old] = str(replacement["id"])
                updated["photos"][index] = replacement
        for placement in updated.get("placements") or []:
            pid = str(placement.get("photoId"))
            if pid in old_to_new:
                placement["photoId"] = old_to_new[pid]
        hydrated = self._hydrate_project(updated)
        return {"cancelled": False, "project": hydrated["project"], "warnings": hydrated["warnings"]}

    # ---------------------------------------------------------------- exports
    def _export_dialog(self, fmt: str, suggested: str = "") -> str | None:
        ext = ".png" if fmt == "png" else ".jpg"
        default = _safe_name(suggested or "Yearly Photo") + ext
        label = "PNG 图片 (*.png)" if fmt == "png" else "JPG 图片 (*.jpg)"
        try:
            import webview

            selected = self._dialog(webview.FileDialog.SAVE, save_filename=default, file_types=(label,))
        except Exception:
            return None
        if not selected:
            return None
        path = str(selected[0] if not isinstance(selected, (str, os.PathLike)) else selected)
        if not path.lower().endswith((".jpg", ".jpeg", ".png")):
            path += ext
        return path

    def pick_export_path(self, format: str = "jpg", name: str = "") -> dict:
        fmt = "png" if str(format).lower() == "png" else "jpg"
        path = self._export_dialog(fmt, name)
        return {"cancelled": path is None, "path": path or ""}

    def start_export(self, snapshot: dict, options: dict | None = None, path: str | None = None) -> dict:
        from .engine import compose

        if not isinstance(snapshot, dict) or not snapshot.get("photos"):
            raise ValueError("没有可导出的照片")
        opts = dict(snapshot.get("export") or {})
        opts.update(options or {})
        fmt = "png" if str(opts.get("format", "jpg")).lower() == "png" else "jpg"
        if not path:
            name = f"{snapshot.get('name') or '年度摄影'}-{int(time.time()) % 100000}"
            path = self._export_dialog(fmt, name)
        if not path:
            return {"cancelled": True}
        target = Path(path).resolve()
        if target.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            target = target.with_suffix(".png" if fmt == "png" else ".jpg")
        # Never overwrite an input photograph.
        source_paths = {Path(str(p.get("path", ""))).resolve() for p in snapshot.get("photos", []) if p.get("path")}
        if target in source_paths:
            raise ValueError("导出位置不能覆盖原始照片")
        target.parent.mkdir(parents=True, exist_ok=True)
        job_id = uuid.uuid4().hex[:16]
        cancelled = threading.Event()
        job = {
            "id": job_id,
            "status": "queued",
            "progress": 0.0,
            "message": "准备导出",
            "path": str(target),
            "error": "",
            "createdAt": _utc_now(),
            "_cancel": cancelled,
        }
        with self._jobs_lock:
            self._jobs[job_id] = job
        thread = threading.Thread(target=self._run_export, args=(job, snapshot, opts, fmt, target), daemon=True, name=f"yearly-export-{job_id}")
        thread.start()
        return {"jobId": job_id, "path": str(target)}

    def _run_export(self, job: dict, snapshot: dict, opts: dict, fmt: str, target: Path):
        from .engine import compose

        job.update(status="running", progress=0.03, message="正在读取原图")
        cancel = job["_cancel"]
        tmp_target: Path | None = None
        try:
            width = int(opts.get("width") or snapshot.get("canvas", {}).get("width") or 4096)
            height = int(opts.get("height") or snapshot.get("canvas", {}).get("height") or width)
            if width < 64 or height < 64 or width > 16384 or height > 16384:
                raise ValueError("导出尺寸超出支持范围（64～16384 像素）")
            layer = str(opts.get("layer") or "full")
            quality = max(40, min(100, int(opts.get("quality", 95))))
            max_bytes = opts.get("maxBytes") or opts.get("maxFileMB")
            if max_bytes and float(max_bytes) < 1000:
                max_bytes = float(max_bytes) * 1024 * 1024
            elif max_bytes:
                max_bytes = float(max_bytes)
            fn = compose.render_poster
            kwargs: dict[str, Any] = {}
            params = inspect.signature(fn).parameters
            for name, value in {
                "output_size": (width, height),
                "layer": layer,
                "fmt": fmt,
                "format": fmt,
                "quality": quality,
                "progress_callback": lambda fraction, text="": job.update(progress=min(0.97, max(0.03, 0.03 + float(fraction) * 0.94)), message=text or "正在合成"),
                "cancel_callback": cancel.is_set,
            }.items():
                if name in params:
                    kwargs[name] = value
            # Positional fallbacks are handled after the engine contract is stable.
            data = fn(snapshot, **kwargs)
            if isinstance(data, dict) and "data" in data:
                data = data["data"]
            if not isinstance(data, (bytes, bytearray)):
                raise RuntimeError("渲染引擎返回了无效结果")
            if cancel.is_set():
                raise ExportCancelled()
            job.update(progress=0.97, message="正在写入文件")
            fd, name = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=target.suffix + ".tmp", dir=str(target.parent))
            os.close(fd)
            tmp_target = Path(name)
            tmp_target.write_bytes(bytes(data))
            if max_bytes and len(data) > max_bytes and fmt != "png":
                # Retry at lower JPG quality without changing pixel dimensions.
                for q in range(quality - 4, 39, -5):
                    if cancel.is_set():
                        raise ExportCancelled()
                    kwargs["quality"] = q
                    retry = fn(snapshot, **kwargs)
                    if isinstance(retry, dict) and "data" in retry:
                        retry = retry["data"]
                    tmp_target.write_bytes(bytes(retry))
                    data = bytes(retry)
                    if len(data) <= max_bytes:
                        break
                else:
                    raise ExportTooLarge("无法在指定体积内保持当前分辨率，请提高体积上限或降低分辨率")
            if cancel.is_set():
                raise ExportCancelled()
            os.replace(tmp_target, target)
            tmp_target = None
            job.update(status="done", progress=1.0, message="导出完成", bytes=len(data))
        except ExportCancelled:
            job.update(status="cancelled", message="已取消导出")
        except Exception as exc:
            if cancel.is_set():
                job.update(status="cancelled", message="已取消导出")
            else:
                job.update(status="error", error=str(exc), message="导出失败")
        finally:
            if tmp_target is not None:
                try:
                    tmp_target.unlink(missing_ok=True)
                except OSError:
                    pass
            job.pop("_cancel", None)

    def export_status(self, job_id: str) -> dict:
        with self._jobs_lock:
            job = self._jobs.get(str(job_id))
            if job is None:
                return {"status": "error", "error": "找不到导出任务", "progress": 0, "message": ""}
            return {k: v for k, v in job.items() if not k.startswith("_")}

    def cancel_export(self, job_id: str) -> dict:
        with self._jobs_lock:
            job = self._jobs.get(str(job_id))
            if job is None:
                return {"ok": False}
            event = job.get("_cancel")
            if event is not None:
                event.set()
            if job["status"] in {"queued", "running"}:
                job.update(status="cancelling", message="正在取消")
            return {"ok": True}

    def open_folder(self, path: str) -> dict:
        target = Path(path).resolve()
        try:
            if target.is_file():
                subprocess.Popen(["explorer", "/select,", str(target)])
            elif target.is_dir():
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                return {"ok": False, "error": "路径不存在"}
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


class ExportCancelled(Exception):
    pass


class ExportTooLarge(Exception):
    pass
