"""Tkinter dashboard."""
import random
import time
import tkinter as tk
from tkinter import messagebox, ttk

from database.storage import DEFAULTS
from debug_log import LOG_PATH, event, exception, open_log_file
from enforcement.controller import KEYS, Controller
from app import settings as winsettings, tray
from notifications.messages import MESSAGES
from tracker.process_detector import find_game
from tracker.session_timer import SessionTimer

POLL_MS = 1000


def clock(seconds):
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}"


class Dashboard:
    def __init__(self, root, storage):
        self.root, self.storage = root, storage
        self.timer = SessionTimer(storage)
        self.ctl = Controller(storage)
        self.game, self.last_scan, self.count = None, 0, 0
        root.title("VALORANT Session Monitor")
        root.geometry("560x730")
        root.protocol("WM_DELETE_WINDOW", self.hide)
        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=8, pady=8)
        home, config, past = (ttk.Frame(tabs, padding=16) for _ in range(3))
        for frame, name in ((home, "Dashboard"), (config, "Settings"), (past, "History")):
            tabs.add(frame, text=name)

        self.status = {}
        labels = ("Game", "Session", "Limit", "Remaining", "Reminders") + KEYS
        for row, name in enumerate(labels):
            ttk.Label(home, text=name).grid(row=row, column=0, sticky="w", pady=5)
            self.status[name] = ttk.Label(home, font=("Segoe UI", 12, "bold"))
            self.status[name].grid(row=row, column=1, sticky="w", padx=20)

        ttk.Button(home, text="Open debug log", command=self.open_debug_log).grid(
            row=len(labels) + 1, column=0, pady=8, sticky="w"
        )
        ttk.Button(home, text="Quit monitor", command=self.quit).grid(
            row=len(labels) + 1, column=1, pady=8, sticky="w"
        )
        ttk.Label(home, text=f"Log: {LOG_PATH}", wraplength=500).grid(
            row=len(labels) + 2, column=0, columnspan=2, sticky="w"
        )

        self.vars = {key: tk.IntVar() for key in (
            "hours", "minutes", "repeat_minutes", "monitoring",
            "notifications", "sound", "auto_close", "countdown_seconds", "startup"
        )}
        ttk.Label(config, text="Preset (hours)").grid(row=0, column=0, sticky="w")
        preset = ttk.Combobox(config, values=[1, 2, 3, 4, 5, 6],
                              state="readonly", width=6)
        preset.grid(row=0, column=1, sticky="w")
        preset.bind("<<ComboboxSelected>>", lambda _: (
            self.vars["hours"].set(int(preset.get())),
            self.vars["minutes"].set(0)
        ))

        fields = (
            ("Custom hours", "hours", 0, 23),
            ("Custom minutes", "minutes", 0, 59),
            ("Repeat reminder (minutes)", "repeat_minutes", 1, 180),
            ("Lobby countdown (seconds)", "countdown_seconds", 5, 300)
        )
        for row, (label, key, low, high) in enumerate(fields, 1):
            ttk.Label(config, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Spinbox(config, from_=low, to=high, textvariable=self.vars[key],
                        width=8).grid(row=row, column=1, sticky="w")

        checks = (
            ("Enable session monitoring", "monitoring"),
            ("Enable notifications", "notifications"),
            ("Notification sound", "sound"),
            ("Close VALORANT automatically", "auto_close"),
            ("Start with Windows", "startup")
        )
        for row, (label, key) in enumerate(checks, 5):
            ttk.Checkbutton(config, text=label, variable=self.vars[key]).grid(
                row=row, column=0, sticky="w"
            )

        ttk.Button(config, text="Save Settings", command=self.save).grid(
            row=10, column=0, pady=12
        )
        ttk.Button(config, text="Reset to Default", command=self.reset).grid(
            row=10, column=1
        )

        self.log = ttk.Treeview(past, columns=("start", "length"),
                                show="headings")
        self.log.heading("start", text="Started")
        self.log.heading("length", text="Duration")
        self.log.pack(fill="both", expand=True)

        self.load(storage.settings())
        self.tray = tray.start(root, self.show, self.quit_now)
        event("dashboard", "initialized", log_path=str(LOG_PATH),
              tray_available=bool(self.tray))
        self.poll()

    def load(self, settings):
        hours, minutes = divmod(settings["limit_minutes"], 60)
        self.vars["hours"].set(hours)
        self.vars["minutes"].set(minutes)
        for key in ("repeat_minutes", "monitoring", "notifications", "sound",
                    "auto_close", "countdown_seconds", "startup"):
            self.vars[key].set(settings[key])

    def save(self):
        try:
            values = {key: variable.get() for key, variable in self.vars.items()}
        except tk.TclError:
            values = None

        if values:
            hours, minutes = values.pop("hours"), values.pop("minutes")
            values["limit_minutes"] = hours * 60 + minutes

        if (not values or hours < 0 or not 0 <= minutes < 60
                or values["limit_minutes"] < 1
                or values["repeat_minutes"] < 1
                or values["countdown_seconds"] < 5):
            event("dashboard", "invalid_settings_rejected", level=30)
            messagebox.showerror(
                "Invalid settings",
                "Enter a positive duration and repeat interval."
            )
            return

        self.storage.save(values)
        event("dashboard", "settings_saved", **values)
        try:
            winsettings.set_startup(bool(values["startup"]))
        except Exception:
            exception("dashboard", "startup_setting_failed")
        self.refresh()

    def reset(self):
        self.load(DEFAULTS)
        self.save()

    def refresh(self):
        now = time.time()
        due = self.timer.tick(self.game, now)
        settings = self.storage.settings()
        limit = settings["limit_minutes"] * 60
        elapsed = self.timer.elapsed(now)

        values = {
            "Game": "Running" if self.game else "Not detected",
            "Session": clock(elapsed),
            "Limit": clock(limit),
            "Remaining": clock(max(0, limit - elapsed)),
            "Reminders": "On" if settings["monitoring"] and settings["notifications"] else "Off"
        }
        for key, value in values.items():
            self.status[key].config(text=value)

        over = bool(settings["monitoring"] and elapsed >= limit)
        self.ctl.step(self.game, now, settings, over)
        for key, value in self.ctl.status.items():
            self.status[key].config(text=value)

        for message in self.ctl.drain():
            self.notify(settings["sound"], message)
        if due:
            self.notify(settings["sound"])

    def poll(self):
        try:
            self.count += 1
            if time.time() - self.last_scan >= 4:
                previous = self.game
                self.game = find_game()
                self.last_scan = time.time()
                if self.game != previous:
                    event("dashboard", "game_process_changed",
                          previous=previous, current=self.game)
            self.refresh()

            if self.count % 30 == 1:
                self.log.delete(*self.log.get_children())
                for started, last, _ in self.storage.history():
                    stamp = time.strftime("%d %b %Y %H:%M", time.localtime(started))
                    self.log.insert("", "end",
                                    values=(stamp, clock(last - started)))

        except Exception:
            exception("dashboard", "poll_failed")
            self.status["Game"].config(text="Error — open debug log")

        self.root.after(POLL_MS, self.poll)

    def notify(self, sound, text=None):
        message = text or random.choice(MESSAGES)
        event("notification", "shown", message=message, sound=bool(sound))
        popup = tk.Toplevel(self.root)
        popup.title("Session reminder")
        popup.attributes("-topmost", True)
        x = popup.winfo_screenwidth() - 340
        y = popup.winfo_screenheight() - 180
        popup.geometry(f"320x100+{x}+{y}")
        ttk.Label(popup, text=message, wraplength=290, padding=14).pack()
        popup.after(12000, popup.destroy)
        if sound:
            popup.bell()

    def open_debug_log(self):
        try:
            event("dashboard", "debug_log_opened")
            open_log_file()
        except Exception:
            exception("dashboard", "open_debug_log_failed")
            messagebox.showerror("Debug log", f"Could not open log file:\n{LOG_PATH}")

    def quit(self):
        if messagebox.askyesno("Quit", "Stop monitoring and close the app?"):
            event("dashboard", "quit_confirmed")
            self.quit_now()

    def hide(self):
        event("dashboard", "window_hidden")
        self.root.withdraw() if self.tray else self.root.iconify()

    def show(self):
        event("dashboard", "window_restored")
        self.root.deiconify()
        self.root.lift()

    def quit_now(self):
        event("dashboard", "quit_now")
        if self.tray:
            self.tray.stop()
        self.root.destroy()
