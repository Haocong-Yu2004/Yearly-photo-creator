"""Windows desktop entry point using pywebview and Edge WebView2."""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import webbrowser
from pathlib import Path

from .api import YearlyPhotoApi
from .server import LocalResourceServer, ResourceRegistry

APP_NAME = "Yearly Photo"
WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"


def _base_dir() -> Path:
    """Directory containing bundled data in development and PyInstaller builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return Path(__file__).resolve().parent.parent


def _state_dir() -> Path:
    override = os.environ.get("YEARLY_PHOTO_STATE_DIR")
    if override:
        return Path(override).resolve()
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return root / "YearlyPhoto"


def _registry_has_webview2() -> bool:
    try:
        import winreg

        keys = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
        ]
        for hive, subkey in keys:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    version, _ = winreg.QueryValueEx(key, "pv")
                    if version and version != "0.0.0.0":
                        return True
            except OSError:
                continue
    except Exception:
        pass
    return False


def webview2_available() -> bool:
    if _registry_has_webview2():
        return True
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "EdgeWebView" / "Application",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "EdgeWebView" / "Application",
    ]
    for base in candidates:
        try:
            if any(child.is_dir() and (child / "msedgewebview2.exe").is_file() for child in base.iterdir()):
                return True
        except OSError:
            continue
    return False


def _message(title: str, body: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, body, title, 0x10)
    except Exception:
        print(f"{title}\n{body}", file=sys.stderr)


def _configure_logging(state_dir: Path, debug: bool) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.FileHandler(state_dir / "app.log", encoding="utf-8")]
    if debug:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Yearly Photo 年度摄影拼图")
    parser.add_argument("--debug", action="store_true", help="打开 WebView 开发者工具并输出日志")
    args = parser.parse_args(argv)

    state_dir = _state_dir()
    _configure_logging(state_dir, args.debug)
    log = logging.getLogger("yearly_photo")

    if not webview2_available():
        _message(
            "缺少 Microsoft Edge WebView2",
            "Yearly Photo 需要 Microsoft Edge WebView2 Runtime。\n\n"
            "请安装微软官方 Evergreen Runtime 后重新打开软件。\n"
            f"下载地址：{WEBVIEW2_URL}",
        )
        try:
            webbrowser.open(WEBVIEW2_URL)
        except Exception:
            pass
        return 2

    base = _base_dir()
    static_dir = base / "frontend" / "dist"
    resource_dir = base / "resources"
    if not (static_dir / "index.html").is_file():
        _message("Yearly Photo 无法启动", f"界面文件缺失：\n{static_dir / 'index.html'}\n\n请重新解压完整的便携包。")
        return 3

    registry = ResourceRegistry()
    server = LocalResourceServer(static_dir, resource_dir, registry).start()
    api = YearlyPhotoApi(
        resource_dir=resource_dir,
        cache_dir=state_dir / "cache",
        state_dir=state_dir,
        registry=registry,
        session=server.session,
        origin=server.origin,
    )
    try:
        import webview

        window = webview.create_window(
            APP_NAME,
            url=f"{server.origin}/",
            js_api=api,
            width=1480,
            height=940,
            min_size=(1024, 680),
            resizable=True,
            confirm_close=False,
            background_color="#F4F4F1",
            text_select=False,
            zoomable=False,
            easy_drag=False,
        )
        api.attach_window(window)

        def on_closing():
            active = any(job.get("status") in {"queued", "running", "cancelling"} for job in api._jobs.values())
            if active:
                try:
                    if not window.create_confirmation_dialog("仍有导出任务", "关闭窗口将中止正在进行的导出，确定关闭吗？"):
                        return False
                except Exception:
                    return True
                for job in api._jobs.values():
                    event = job.get("_cancel")
                    if event is not None:
                        event.set()
            return True

        window.events.closing += on_closing
        log.info("Starting %s at %s", APP_NAME, server.origin)
        webview.start(
            gui="edgechromium",
            debug=args.debug,
            private_mode=False,
            storage_path=str(state_dir / "webview"),
            icon=str(resource_dir / "icons" / "app.ico") if (resource_dir / "icons" / "app.ico").is_file() else None,
        )
        return 0
    except Exception as exc:
        log.exception("Failed to start desktop UI")
        detail = str(exc).strip()
        _message(APP_NAME, f"软件启动失败：\n{detail[:700]}\n\n详细日志：{state_dir / 'app.log'}")
        return 1
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
