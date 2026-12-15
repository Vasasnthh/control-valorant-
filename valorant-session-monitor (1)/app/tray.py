"""Optional tray icon."""


def start(root, show, quit_now):
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    image = Image.new("RGB", (64, 64), "red")
    ImageDraw.Draw(image).rectangle((16, 16, 48, 48), fill="white")
    menu = pystray.Menu(pystray.MenuItem("Open", lambda *_: root.after(0, show), default=True),
                        pystray.MenuItem("Quit", lambda *_: root.after(0, quit_now)))
    icon = pystray.Icon("vsm", image, "VALORANT Session Monitor", menu)
    icon.run_detached()
    return icon
