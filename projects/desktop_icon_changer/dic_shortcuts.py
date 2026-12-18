"""Read and rewrite Windows shortcut (.lnk) icon locations.

Everything goes through the shell's own `WScript.Shell` COM object, which is
what Explorer uses to persist a link: reading it gives the exact
`IconLocation` string, and saving it rewrites the link in place without
touching the target, arguments or working directory.

Writes to `C:\\Users\\Public\\Desktop` need administrator rights, so those are
delegated to a single elevated PowerShell process (one UAC prompt).
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dic_paths import AppPaths

CREATE_NO_WINDOW = 0x08000000
POWERSHELL = Path(os.environ.get('SystemRoot', r'C:\Windows')) / (
    'System32/WindowsPowerShell/v1.0/powershell.exe'
)

USER_DESKTOP = Path(os.environ.get('USERPROFILE', '')) / 'Desktop'
PUBLIC_DESKTOP = Path(r'C:\Users\Public\Desktop')

SCOPE_USER = 'user'
SCOPE_PUBLIC = 'public'

_ICON_RE = re.compile(
    r'^\s*(?:"(?P<quoted>[^"]*)"|(?P<plain>[^,]*?))\s*(?:,\s*(?P<index>-?\d+))?\s*$'
)

_SCAN_PS = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$shell = New-Object -ComObject WScript.Shell
$items = New-Object System.Collections.ArrayList
foreach ($dir in @($env:DIC_USER_DIR, $env:DIC_PUBLIC_DIR)) {
    if ([string]::IsNullOrWhiteSpace($dir)) { continue }
    if (-not (Test-Path -LiteralPath $dir)) { continue }
    Get-ChildItem -LiteralPath $dir -Filter *.lnk -File -ErrorAction SilentlyContinue |
        ForEach-Object {
            $file = $_
            try {
                $lnk = $shell.CreateShortcut($file.FullName)
                $null = $items.Add([ordered]@{
                    lnkPath      = $file.FullName
                    dir          = $dir
                    target       = $lnk.TargetPath
                    arguments    = $lnk.Arguments
                    workdir      = $lnk.WorkingDirectory
                    description  = $lnk.Description
                    iconLocation = $lnk.IconLocation
                    error        = ''
                })
            } catch {
                $null = $items.Add([ordered]@{
                    lnkPath      = $file.FullName
                    dir          = $dir
                    target       = ''
                    arguments    = ''
                    workdir      = ''
                    description  = ''
                    iconLocation = ''
                    error        = $_.Exception.Message
                })
            }
        }
}
[System.IO.File]::WriteAllText(
    $env:DIC_OUT,
    (ConvertTo-Json -InputObject @($items) -Depth 4 -Compress),
    (New-Object System.Text.UTF8Encoding($false)))
"""

_WRITE_PS = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$result = [ordered]@{ ok = $false; icon = ''; error = '' }
try {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($env:DIC_LNK)
    $link.IconLocation = $env:DIC_ICON
    $link.Save()
    $check = $shell.CreateShortcut($env:DIC_LNK)
    $result.icon = $check.IconLocation
    $result.ok = $true
} catch {
    $result.error = $_.Exception.Message
}
[System.IO.File]::WriteAllText(
    $env:DIC_OUT,
    (ConvertTo-Json -InputObject $result -Compress),
    (New-Object System.Text.UTF8Encoding($false)))
"""

# Shared by the elevated branch: it can either rewrite an icon location
# (`-Lnk` + `-Icon`) or put a backed up link file back (`-CopyFrom` + `-CopyTo`).
_ELEVATED_PS = r"""
param(
    [string]$Lnk = '',
    [string]$Icon = '',
    [string]$CopyFrom = '',
    [string]$CopyTo = '',
    [string]$Out = ''
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$result = [ordered]@{ ok = $false; icon = ''; error = '' }
try {
    if ($CopyFrom -and $CopyTo) {
        Copy-Item -LiteralPath $CopyFrom -Destination $CopyTo -Force
        & icacls.exe $CopyTo /reset | Out-Null
    }
    if ($Lnk -and $Icon) {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($Lnk)
        $link.IconLocation = $Icon
        $link.Save()
        $check = $shell.CreateShortcut($Lnk)
        $result.icon = $check.IconLocation
        # Files moved out of Public Desktop keep an administrator-owned ACL
        # that denies writes to the current user; restore inherited rights.
        & icacls.exe $Lnk /reset | Out-Null
    }
    $result.ok = $true
} catch {
    $result.error = $_.Exception.Message
}
[System.IO.File]::WriteAllText(
    $Out,
    (ConvertTo-Json -InputObject $result -Compress),
    (New-Object System.Text.UTF8Encoding($false)))
"""


# --------------------------------------------------------------------- model


@dataclass
class Shortcut:
    lnk_path: Path
    scope: str
    target: str = ''
    arguments: str = ''
    workdir: str = ''
    description: str = ''
    icon_location: str = ''
    error: str = ''

    @property
    def name(self) -> str:
        return self.lnk_path.name

    @property
    def display_name(self) -> str:
        return self.lnk_path.stem

    @property
    def icon_file(self) -> str:
        return parse_icon_location(self.icon_location)[0]

    @property
    def icon_index(self) -> int:
        return parse_icon_location(self.icon_location)[1]

    @property
    def target_exists(self) -> bool:
        return _file_exists(self.target)

    @property
    def icon_exists(self) -> bool:
        return _file_exists(self.icon_file)

    @property
    def icon_kind(self) -> str:
        """`default`, `missing`, `target`, `ico` or `resource`."""
        icon_file = self.icon_file
        if not icon_file:
            return 'default'
        if not self.icon_exists:
            return 'missing'
        if self.target and _same_file(icon_file, self.target):
            return 'target'
        if icon_file.lower().endswith('.ico'):
            return 'ico'
        return 'resource'

    @property
    def state(self) -> str:
        """`ok`, `dead` (target gone), `broken-icon` or `special` (no target)."""
        if self.error:
            return 'error'
        if not self.target:
            return 'special'
        if not self.target_exists:
            return 'dead'
        if self.icon_kind == 'missing':
            return 'broken-icon'
        return 'ok'


@dataclass
class Backup:
    directory: Path
    lnk_copy: Path
    lnk_path: Path
    original_icon: str
    applied_icon: str
    created_at: str


@dataclass
class ActionResult:
    ok: bool
    message: str
    backup: Backup | None = None
    icon_location: str = ''
    refreshed: bool = False


# ---------------------------------------------------------------- primitives


def parse_icon_location(raw: str) -> tuple[str, int]:
    """Splits `"C:\\dir\\app.exe",0` into `('C:\\dir\\app.exe', 0)`."""
    text = (raw or '').strip()
    if not text:
        return '', 0
    match = _ICON_RE.match(text)
    if not match:
        return text, 0
    path = match.group('quoted')
    if path is None:
        path = match.group('plain') or ''
    index = match.group('index')
    return path.strip(), int(index) if index else 0


def make_icon_location(ico_path: str | Path, index: int = 0) -> str:
    return f'"{Path(ico_path).resolve()}",{index}'


def _file_exists(path: str) -> bool:
    if not path:
        return False
    try:
        return Path(os.path.expandvars(path)).is_file()
    except OSError:
        return False


def _same_file(left: str, right: str) -> bool:
    try:
        left_path = os.path.normcase(os.path.abspath(os.path.expandvars(left)))
        right_path = os.path.normcase(
            os.path.abspath(os.path.expandvars(right))
        )
    except OSError:
        return False
    return left_path == right_path


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except AttributeError, OSError:
        return False


def _is_writable(path: Path) -> bool:
    try:
        with open(path, 'r+b'):
            return True
    except OSError:
        return False


def needs_elevation(lnk_path: str | Path) -> bool:
    """True when the link can only be written with administrator rights."""
    return not is_admin() and not _is_writable(Path(lnk_path))


def _powershell_args(script: str) -> list[str]:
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


def _run_powershell(
    script: str, env_extra: dict[str, str]
) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run(
        _powershell_args(script),
        capture_output=True,
        env=env,
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )


def _read_json_result(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except OSError, ValueError:
        return {}


def _clean_stderr(raw: bytes | None) -> str:
    """PowerShell writes progress records as CLIXML when stderr is a pipe."""
    text = (raw or b'').decode('utf-8', errors='replace')
    text = re.sub(r'#< CLIXML.*?</Objs>', ' ', text, flags=re.DOTALL)
    text = re.sub(r'<[^>]+>', ' ', text)
    return ' '.join(text.split())


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _run_elevated(params: dict[str, str]) -> tuple[bool, str, str]:
    """Runs the elevated helper once. Returns `(ok, message, icon)`.

    `params` maps script parameter names (without the dash) to values; `Out`
    is injected here because the result is read back through a temp file.
    """
    with tempfile.TemporaryDirectory(prefix='dic-elevated-') as temp:
        temp_dir = Path(temp)
        script = temp_dir / 'apply.ps1'
        script.write_text(_ELEVATED_PS, encoding='utf-8-sig')
        out_file = temp_dir / 'result.json'
        args = {**params, 'Out': str(out_file)}

        pairs: list[str] = []
        for key, value in args.items():
            pairs.extend([f'-{key}', value])
        elements = [
            '-NoProfile',
            '-ExecutionPolicy',
            'Bypass',
            '-File',
            str(script),
        ]
        elements.extend(pairs)
        # Start-Process joins array items with spaces without quoting them, so
        # paths containing spaces (e.g. "AirPods Desktop.lnk") used to break
        # parameter binding. Pass one pre-quoted command line string instead.
        command_line = subprocess.list2cmdline(elements)
        launcher = (
            f'$p = Start-Process -FilePath {_ps_quote(str(POWERSHELL))} -Verb RunAs '
            f'-Wait -PassThru -WindowStyle Hidden -ArgumentList '
            f'{_ps_quote(command_line)}\n'
            'if ($p) { exit $p.ExitCode } else { exit 1 }\n'
        )
        proc = subprocess.run(
            _powershell_args(launcher),
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        result = _read_json_result(out_file)
        if not result:
            stderr = _clean_stderr(proc.stderr)
            if 'cancel' in stderr.lower():
                return (
                    False,
                    'Elevation was cancelled, nothing was changed.',
                    '',
                )
            if not stderr:
                return False, 'Elevation was blocked before it started.', ''
            return False, f'Elevation failed: {stderr[:300]}', ''
        if not result.get('ok'):
            return False, str(result.get('error') or 'unknown error'), ''
        return True, '', str(result.get('icon') or '')


# --------------------------------------------------------------------- scan


def scan_desktops() -> list[Shortcut]:
    """Lists every `.lnk` on the user and the public desktop."""
    with tempfile.TemporaryDirectory(prefix='dic-scan-') as temp:
        out_file = Path(temp) / 'scan.json'
        proc = _run_powershell(
            _SCAN_PS,
            {
                'DIC_USER_DIR': str(USER_DESKTOP),
                'DIC_PUBLIC_DIR': str(PUBLIC_DESKTOP),
                'DIC_OUT': str(out_file),
            },
        )
        raw = _read_json_result(out_file)
        if not out_file.exists():
            detail = _clean_stderr(proc.stderr)
            raise RuntimeError(
                f'Could not read the desktops: {detail or proc.returncode}'
            )
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        raw = []

    shortcuts: list[Shortcut] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        lnk_path = Path(str(item.get('lnkPath') or ''))
        if not lnk_path.name:
            continue
        parent = str(item.get('dir') or lnk_path.parent)
        scope = (
            SCOPE_PUBLIC
            if os.path.normcase(parent) == os.path.normcase(str(PUBLIC_DESKTOP))
            else SCOPE_USER
        )
        shortcuts.append(
            Shortcut(
                lnk_path=lnk_path,
                scope=scope,
                target=str(item.get('target') or ''),
                arguments=str(item.get('arguments') or ''),
                workdir=str(item.get('workdir') or ''),
                description=str(item.get('description') or ''),
                icon_location=str(item.get('iconLocation') or ''),
                error=str(item.get('error') or ''),
            )
        )
    shortcuts.sort(
        key=lambda item: (item.display_name.casefold(), item.scope)
    )
    return shortcuts


# ------------------------------------------------------------------- backups


def create_backup(paths: AppPaths, shortcut: Shortcut, new_icon: str) -> Backup:
    """Copies the link into `data/backups/<timestamp>/` before it is changed."""
    paths.ensure_data_dir()
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    directory = paths.backups_dir / stamp
    counter = 2
    while directory.exists():
        directory = paths.backups_dir / f'{stamp}-{counter}'
        counter += 1
    directory.mkdir(parents=True)

    copy_path = directory / shortcut.name
    shutil.copy2(shortcut.lnk_path, copy_path)

    backup = Backup(
        directory=directory,
        lnk_copy=copy_path,
        lnk_path=shortcut.lnk_path,
        original_icon=shortcut.icon_location,
        applied_icon=new_icon,
        created_at=datetime.now().isoformat(timespec='seconds'),
    )
    manifest = {
        'lnkPath': str(shortcut.lnk_path),
        'backupFile': copy_path.name,
        'scope': shortcut.scope,
        'originalIcon': backup.original_icon,
        'appliedIcon': new_icon,
        'createdAt': backup.created_at,
    }
    (directory / 'manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8'
    )
    return backup


def list_backups(paths: AppPaths, lnk_path: str | Path) -> list[Backup]:
    """All backups of one shortcut, newest first."""
    return [
        item for item in all_backups(paths) if item.lnk_path == Path(lnk_path)
    ]


def all_backups(paths: AppPaths) -> list[Backup]:
    """Every backup on disk, newest first."""
    if not paths.backups_dir.is_dir():
        return []
    found: list[Backup] = []
    for directory in sorted(paths.backups_dir.iterdir(), reverse=True):
        manifest = _read_json_result(directory / 'manifest.json')
        if not manifest:
            continue
        copy_path = directory / str(manifest.get('backupFile') or '')
        if not copy_path.is_file():
            continue
        found.append(
            Backup(
                directory=directory,
                lnk_copy=copy_path,
                lnk_path=Path(str(manifest.get('lnkPath') or '')),
                original_icon=str(manifest.get('originalIcon') or ''),
                applied_icon=str(manifest.get('appliedIcon') or ''),
                created_at=str(manifest.get('createdAt') or ''),
            )
        )
    return found


def latest_backup(paths: AppPaths, lnk_path: str | Path) -> Backup | None:
    backups = list_backups(paths, lnk_path)
    return backups[0] if backups else None


# ------------------------------------------------------------------- actions


def apply_icon(
    paths: AppPaths, shortcut: Shortcut, ico_path: str | Path, index: int = 0
) -> ActionResult:
    ico = Path(ico_path)
    if not ico.is_file():
        return ActionResult(False, f'Icon file not found: {ico}')
    if ico.suffix.lower() != '.ico':
        return ActionResult(
            False, f'Expected an .ico file, got "{ico.suffix}".'
        )

    spec = make_icon_location(ico, index)
    backup = create_backup(paths, shortcut, spec)

    elevated = needs_elevation(shortcut.lnk_path)
    if elevated:
        ok, detail, written = _run_elevated(
            {'Lnk': str(shortcut.lnk_path), 'Icon': spec}
        )
    else:
        with tempfile.TemporaryDirectory(prefix='dic-write-') as temp:
            out_file = Path(temp) / 'write.json'
            _run_powershell(
                _WRITE_PS,
                {
                    'DIC_LNK': str(shortcut.lnk_path),
                    'DIC_ICON': spec,
                    'DIC_OUT': str(out_file),
                },
            )
            result = _read_json_result(out_file)
        ok = bool(result.get('ok'))
        detail = str(result.get('error') or 'no result from the shell')
        written = str(result.get('icon') or '')

    if not ok:
        return ActionResult(
            False,
            f'Could not update {shortcut.name}: {detail} '
            f'(backup kept in {backup.directory})',
            backup=backup,
        )

    refreshed = refresh_icon_cache()
    return ActionResult(
        True,
        f'Icon updated. IconLocation is now {written or spec}'
        + (' (elevated)' if elevated else '')
        + f'. Backup: {backup.directory}',
        backup=backup,
        icon_location=written or spec,
        refreshed=refreshed,
    )


def restore_latest(paths: AppPaths, shortcut: Shortcut) -> ActionResult:
    backup = latest_backup(paths, shortcut.lnk_path)
    if backup is None:
        return ActionResult(False, f'No backup found for {shortcut.name}.')

    if needs_elevation(shortcut.lnk_path):
        ok, detail, _ = _run_elevated(
            {'CopyFrom': str(backup.lnk_copy), 'CopyTo': str(shortcut.lnk_path)}
        )
    else:
        try:
            shutil.copy2(backup.lnk_copy, shortcut.lnk_path)
            ok, detail = True, ''
        except OSError as exc:
            ok, detail = False, str(exc)

    if not ok:
        return ActionResult(
            False, f'Could not restore {shortcut.name}: {detail}', backup=backup
        )

    refreshed = refresh_icon_cache()
    return ActionResult(
        True,
        f'{shortcut.name} restored from {backup.directory} '
        f'(icon was {backup.original_icon or "default"}).',
        backup=backup,
        icon_location=backup.original_icon,
        refreshed=refreshed,
    )


def refresh_icon_cache() -> bool:
    """Asks Explorer to drop its icon cache and repaint the desktop."""
    ok = False
    try:
        subprocess.run(
            ['ie4uinit.exe', '-show'],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        ok = True
    except OSError:
        ok = False
    try:
        # 0x08000000 = SHCNE_ASSOCCHANGED, 0 = SHCNF_IDLIST
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except AttributeError, OSError:
        pass
    return ok


def pick_ico_file(initial_dir: str = '') -> str:
    """Native open dialog (Flet's file picker varies per platform)."""
    script = r"""
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = 'Select an icon'
$dialog.Filter = 'Icon files (*.ico)|*.ico|All files (*.*)|*.*'
$dialog.CheckFileExists = $true
if ($env:DIC_INITIAL) { $dialog.InitialDirectory = $env:DIC_INITIAL }
$picked = ''
if ($dialog.ShowDialog() -eq 'OK') { $picked = $dialog.FileName }
[System.IO.File]::WriteAllText(
    $env:DIC_OUT,
    $picked,
    (New-Object System.Text.UTF8Encoding($false)))
"""
    with tempfile.TemporaryDirectory(prefix='dic-pick-') as temp:
        out_file = Path(temp) / 'picked.txt'
        env = dict(os.environ)
        env['DIC_INITIAL'] = initial_dir
        env['DIC_OUT'] = str(out_file)
        subprocess.run(
            _powershell_args(script), capture_output=True, env=env, check=False
        )
        try:
            return out_file.read_text(encoding='utf-8-sig').strip()
        except OSError:
            return ''


if __name__ == '__main__':
    # Quick CLI self-test: `python dic_shortcuts.py`
    for item in scan_desktops()[: int(sys.argv[1]) if len(sys.argv) > 1 else 8]:
        print(f'{item.scope:6} {item.state:11} {item.name}')
        print(f'       target: {item.target}')
        print(f'       icon:   {item.icon_location} ({item.icon_kind})')
