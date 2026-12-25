"""Convenience launcher used in development and as the PyInstaller entry."""

import multiprocessing

from yearly_photo.desktop import main


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
