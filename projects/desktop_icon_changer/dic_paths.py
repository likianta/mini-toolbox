"""Where Desktop Icon Changer keeps its runtime files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class AppPaths:
    """Runtime layout.

    The data folder sits one level above the app (in `projects/data`), so the
    Flet watcher around this folder never sees backup files appear and reload
    the app in the middle of an apply.
    """

    home: Path

    @classmethod
    def resolve(cls) -> AppPaths:
        return cls(Path(__file__).resolve().parent)

    @property
    def data_dir(self) -> Path:
        return self.home.parent / 'data' / 'desktop_icon_changer'

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / 'backups'

    @property
    def icons_dir(self) -> Path:
        return self.data_dir / 'icons'

    @property
    def assets_dir(self) -> Path:
        return self.home / 'assets'

    @property
    def example_icon(self) -> Path:
        return self.assets_dir / 'example_icon.ico'

    def ensure_data_dir(self) -> None:
        self.backups_dir.mkdir(parents=True, exist_ok=True)
