"""Optional system tray icon."""
from debug_log import event, exception


def start(root, show, quit_now):
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError as error:
        event("tray", "unavailable", level=30, reason=str(error))
        return None

    try:
        image = Image.new("RGB", (64, 64), "red")
        ImageDraw.Draw(image).rectangle((16, 16, 48, 48), fill="white")
        menu = pystray.Menu(
            pystray.MenuItem("Open", lambda *_: root.after(0, show), default=True),
            pystray.MenuItem("Quit", lambda *_: root.after(0, quit_now))
        )
        icon = pystray.Icon("vsm", image, "VALORANT Session Monitor", menu)
        icon.run_detached()
        event("tray", "started")
        return icon
    except Exception:
        exception("tray", "startup_failed")
        return None
