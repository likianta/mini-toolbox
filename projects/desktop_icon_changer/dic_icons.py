"""Extract and cache shortcut icons as PNG files for the UI."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tempfile
from pathlib import Path

from dic_paths import AppPaths
from dic_shortcuts import Shortcut
from PIL import Image

CREATE_NO_WINDOW = 0x08000000
ICON_SIZE = 256
_CACHE_VERSION = 2
POWERSHELL = Path(os.environ.get('SystemRoot', r'C:\Windows')) / (
    'System32/WindowsPowerShell/v1.0/powershell.exe'
)

_EXTRACT_PS = r"""
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class DicIconNative {
  [DllImport("user32.dll", CharSet=CharSet.Unicode)]
  public static extern uint PrivateExtractIcons(
    string szFileName, int nIconIndex, int cxIcon, int cyIcon,
    IntPtr[] phicon, uint[] piconid, uint nIcons, uint flags);
  [DllImport("user32.dll")]
  public static extern bool DestroyIcon(IntPtr hIcon);
}
"@
$ErrorActionPreference = 'Stop'
$jobs = Get-Content -LiteralPath $env:DIC_JOBS -Raw -Encoding UTF8 |
    ConvertFrom-Json
foreach ($job in $jobs) {
    try {
        $icon = $null
        $hicon = [IntPtr]::Zero
        if ($job.ico) {
            $icon = [System.Drawing.Icon]::new([string]$job.path, 256, 256)
        } else {
            $icons = New-Object IntPtr[] 1
            $ids = New-Object uint32[] 1
            $count = [DicIconNative]::PrivateExtractIcons(
                [string]$job.path, [int]$job.index, 256, 256,
                $icons, $ids, 1, 0)
            if ($count -gt 0 -and $icons[0] -ne [IntPtr]::Zero) {
                $hicon = $icons[0]
                $icon = [System.Drawing.Icon]::FromHandle($hicon)
            }
        }
        if ($null -ne $icon) {
            $bitmap = $icon.ToBitmap()
            $bitmap.Save(
                [string]$job.out, [System.Drawing.Imaging.ImageFormat]::Png)
            $bitmap.Dispose()
            $icon.Dispose()
        }
        if ($hicon -ne [IntPtr]::Zero) {
            [DicIconNative]::DestroyIcon($hicon) | Out-Null
        }
    } catch {
    }
}
"""


def _powershell_args(script: str) -> list[str]:
    import base64

    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    return [
        str(POWERSHELL),
        '-NoProfile',
        '-NonInteractive',
        '-ExecutionPolicy',
        'Bypass',
        '-EncodedCommand',
        encoded,
    ]


def icon_source(shortcut: Shortcut) -> tuple[str, int, bool] | None:
    """Returns `(file, index, is_ico)` for the shortcut's current icon."""
    if shortcut.icon_kind in ('ico', 'target', 'resource') and shortcut.icon_exists:
        path = shortcut.icon_file
        return path, shortcut.icon_index, path.lower().endswith('.ico')
    if shortcut.target and Path(shortcut.target).is_file():
        path = shortcut.target
        return path, 0, path.lower().endswith('.ico')
    return None


def _cache_file(paths: AppPaths, source: str, index: int) -> Path:
    try:
        mtime = Path(source).stat().st_mtime_ns
    except OSError:
        mtime = 0
    digest = hashlib.sha1(
        f'v{_CACHE_VERSION}|{source.lower()}|{index}|{mtime}'.encode()
    ).hexdigest()[:16]
    return paths.icons_dir.joinpath(f'{digest}.png')


def ensure_icons(paths: AppPaths, shortcuts: list[Shortcut]) -> dict[str, Path]:
    """Extracts missing icons in one PowerShell pass; keys are lnk paths."""
    result: dict[str, Path] = {}
    jobs: list[dict[str, object]] = []
    for shortcut in shortcuts:
        source = icon_source(shortcut)
        if source is None:
            continue
        path, index, is_ico = source
        target = _cache_file(paths, path, index)
        result[str(shortcut.lnk_path)] = target
        if target.is_file():
            continue
        if is_ico:
            # System.Drawing.Icon garbles PNG-compressed .ico frames; decode
            # .ico files with Pillow instead.
            png = ico_preview_png(path)
            if png:
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(png)
                except OSError:
                    pass
            continue
        jobs.append(
            {
                'path': path,
                'index': index,
                'ico': False,
                'out': str(target),
            }
        )

    if jobs:
        paths.icons_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='dic-icons-') as temp:
            jobs_file = Path(temp) / 'jobs.json'
            jobs_file.write_text(
                json.dumps(jobs, ensure_ascii=False), encoding='utf-8'
            )
            env = dict(os.environ)
            env['DIC_JOBS'] = str(jobs_file)
            try:
                subprocess.run(
                    _powershell_args(_EXTRACT_PS),
                    capture_output=True,
                    env=env,
                    creationflags=CREATE_NO_WINDOW,
                    check=False,
                )
            except OSError:
                pass

    return {
        key: path
        for key, path in result.items()
        if path.is_file()
    }


def ico_preview_png(path: str, size: int = ICON_SIZE) -> bytes | None:
    """Converts an `.ico` file to PNG bytes for the new-icon preview."""
    try:
        with Image.open(path) as image:
            if image.format == 'ICO' and hasattr(image, 'ico'):
                sizes = image.ico.sizes()
                if sizes:
                    best = max(sizes, key=lambda item: item[0] * item[1])
                    image = image.ico.getimage(best)
            frame = image.convert('RGBA')
            frame.thumbnail((size, size))
            canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            offset = ((size - frame.width) // 2, (size - frame.height) // 2)
            canvas.paste(frame, offset, frame)
            buffer = io.BytesIO()
            canvas.save(buffer, format='PNG')
            return buffer.getvalue()
    except (OSError, ValueError):
        return None
