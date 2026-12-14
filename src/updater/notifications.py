"""Native Windows desktop notifications with zero third-party dependencies."""

from __future__ import annotations

import base64
import json
import os
import subprocess


def send_windows_notification(title: str, message: str, duration_ms: int = 8000) -> bool:
    """Display a non-blocking Windows tray balloon notification (no Admin rights required)."""
    if os.name != "nt":
        return False

    title_lit = json.dumps(title)
    msg_lit = json.dumps(message)
    ps_script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = [System.Drawing.SystemIcons]::Information
$icon.Visible = $true
$icon.BalloonTipTitle = {title_lit}
$icon.BalloonTipText = {msg_lit}
$icon.ShowBalloonTip({int(duration_ms)})
Start-Sleep -Milliseconds {int(duration_ms) + 1000}
$icon.Dispose()
"""
    encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
    CREATE_NO_WINDOW = 0x08000000
    subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-WindowStyle",
            "Hidden",
            "-EncodedCommand",
            encoded,
        ],
        creationflags=CREATE_NO_WINDOW,
    )
    return True
