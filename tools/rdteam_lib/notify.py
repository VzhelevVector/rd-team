"""Notifications of the operating system. The text is passed as data, never as part of a script."""
import os
import subprocess
import sys

WINDOWS_TOAST = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template)
$text = $xml.GetElementsByTagName('text')
$text.Item(0).AppendChild($xml.CreateTextNode($env:RDTEAM_NOTIFY_TITLE)) | Out-Null
$text.Item(1).AppendChild($xml.CreateTextNode($env:RDTEAM_NOTIFY_TEXT)) | Out-Null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($toast)
"""


def command(title, text, platform=sys.platform):
    """(argv, extra environment) that shows the notification, or None where there is none."""
    if platform == "win32":
        return (["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_TOAST],
                {"RDTEAM_NOTIFY_TITLE": title, "RDTEAM_NOTIFY_TEXT": text})
    if platform == "darwin":
        script = ["on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run"]
        return ["osascript", *(part for line in script for part in ("-e", line)), title, text], {}
    return None


def show(title, text):
    """Best effort: a missing notification must not stop the team."""
    found = command(title, text)
    if not found:
        return
    argv, extra = found
    try:
        subprocess.Popen(argv, env={**os.environ, **extra}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        pass
