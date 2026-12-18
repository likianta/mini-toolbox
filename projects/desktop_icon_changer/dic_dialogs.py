"""Dialogs for Desktop Icon Changer."""

from __future__ import annotations

import flet as ft

MUTED = ft.Colors.ON_SURFACE_VARIANT


class ElevationDialog(ft.AlertDialog):
    """Shown before touching a shortcut on the public desktop.

    Writing there needs administrator rights, so the app relaunches one
    PowerShell process through UAC instead of failing halfway.
    """

    def __init__(self, page: ft.Page, shortcut_name: str, on_continue) -> None:
        self.host_page = page
        self._on_continue = on_continue

        def proceed() -> None:
            self.host_page.pop_dialog()
            self._on_continue()

        super().__init__(
            modal=True,
            title=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.ADMIN_PANEL_SETTINGS, color=ft.Colors.PRIMARY
                    ),
                    ft.Text(
                        'Administrator rights required',
                        size=17,
                        weight=ft.FontWeight.BOLD,
                    ),
                ],
                spacing=10,
            ),
            content=ft.Container(
                width=460,
                content=ft.Column(
                    [
                        ft.Text(
                            f'{shortcut_name} is not writable by the current '
                            'user (it may live on the public desktop, or it '
                            'kept administrator-only permissions after being '
                            'moved).',
                            size=12,
                        ),
                        ft.Text(
                            'A Windows UAC prompt will appear. Approve it to apply '
                            'the change; cancelling it leaves the shortcut untouched.',
                            size=12,
                            color=MUTED,
                        ),
                    ],
                    spacing=8,
                    tight=True,
                ),
            ),
            actions=[
                ft.TextButton(
                    key='dialog:cancel',
                    content='Cancel',
                    on_click=lambda e: self.host_page.pop_dialog(),
                ),
                ft.FilledButton(
                    key='dialog:continue',
                    content='Continue',
                    icon=ft.Icons.SHIELD_OUTLINED,
                    on_click=lambda e: proceed(),
                ),
            ],
        )
