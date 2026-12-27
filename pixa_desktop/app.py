"""Gtk.Application: one process owns the data, the desktop widgets, the window and the reminder."""

import datetime as dt
import os
import shutil
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import ui  # noqa: E402
from .store import Store, today  # noqa: E402
from .templates import TEMPLATES, template_keys  # noqa: E402

APP_ID = "io.github.wgoldthwaite.PixaDesktop"
AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                         "autostart", "pixa-desktop.desktop")


def launcher_command():
    exe = shutil.which("pixa-desktop") or os.path.expanduser("~/.local/bin/pixa-desktop")
    if os.access(exe, os.X_OK):
        return exe
    pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f"env PYTHONPATH={pkg_parent} {sys.executable} -m pixa_desktop"


class PixaApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.add_main_option("hidden", ord("b"), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Start in the background: show only the desktop widgets", None)
        self.add_main_option("demo", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Fill the data with example logs (only when there are no logs yet)", None)
        self.add_main_option("quit", ord("q"), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Quit the running instance", None)
        self.store = None
        self.window = None
        self.widgets = {}
        self.theme = "light"

    # ---------- lifecycle ----------
    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_application_name("Pixa")
        self.store = Store()
        self.theme = ui.resolve_theme(self.store.settings["theme"])
        ui.apply_css(self.theme)
        self.store.connect(self._changed)
        open_action = Gio.SimpleAction.new("open", None)
        open_action.connect("activate", lambda *_: self.show_main())
        self.add_action(open_action)
        self.hold()  # keep running for the widgets even when the window is closed
        GLib.timeout_add_seconds(30, self._check_reminder)

    def do_command_line(self, cmd):
        opts = cmd.get_options_dict().end().unpack()
        if opts.get("quit"):
            self.quit()
            return 0
        if opts.get("demo") and not self.store.logs:
            from .demo import seed
            seed(self.store)
        self._first_run()
        self.sync_widgets()
        if not opts.get("hidden"):
            self.show_main()
        return 0

    def _first_run(self):
        s = self.store.settings
        if s.get("initialized"):
            return
        if not self.store.logs:
            tpl = TEMPLATES[0]
            self.store.create_log(tpl["title"], today().year, template_keys(tpl))
        if not s["widgets"]:
            self.store.add_widget(self.store.logs_for_year(today().year)[0]["id"]
                                  if self.store.logs_for_year(today().year) else None, "medium")
        s["initialized"] = True
        self.store.save()

    def show_main(self, log_id=None):
        if self.window is None:
            from .main_window import MainWindow
            self.window = MainWindow(self)
            self.window.connect("destroy", self._window_closed)
            self.window.show_all()
        if log_id:
            self.window.open_log(log_id)
        self.window.present()

    def _window_closed(self, *_):
        self.window = None

    # ---------- store changes ----------
    def _changed(self, what):
        if what in ("widgets", "all", "logs"):
            self.sync_widgets()
        for w in self.widgets.values():
            w.refresh(what)

    def sync_widgets(self):
        from .widget import DesktopWidget
        wanted = {w["id"]: w for w in self.store.widgets()}
        for wid in list(self.widgets):
            if wid not in wanted:
                self.widgets.pop(wid).destroy()
        for wid, cfg in wanted.items():
            if wid not in self.widgets:
                self.widgets[wid] = DesktopWidget(self, cfg)

    def add_widget(self, log_id):
        if log_id is None:
            logs = self.store.logs_for_year(today().year) or self.store.logs
            log_id = logs[0]["id"] if logs else None
        self.store.add_widget(log_id, "medium")
        if self.window:
            self.window.show_toast("Widget added to your desktop")

    def set_theme(self, setting):
        self.store.settings["theme"] = setting
        self.theme = ui.resolve_theme(setting)
        ui.apply_css(self.theme)
        self.store.changed("settings")
        if self.window:
            self.window.set_theme(self.theme)
        for w in self.widgets.values():
            w.refresh("theme")

    # ---------- autostart ----------
    def autostart_enabled(self):
        return os.path.exists(AUTOSTART)

    def set_autostart(self, enabled):
        if enabled:
            os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
            with open(AUTOSTART, "w", encoding="utf-8") as fh:
                fh.write("[Desktop Entry]\nType=Application\nName=Pixa Desktop widgets\n"
                         f"Exec={launcher_command()} --hidden\nIcon=pixa-desktop\n"
                         "X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=5\nNoDisplay=false\n")
        elif os.path.exists(AUTOSTART):
            os.remove(AUTOSTART)

    # ---------- reminder ----------
    def _check_reminder(self):
        s = self.store.settings
        if not s["reminder_enabled"]:
            return True
        now = dt.datetime.now()
        hh, mm = [int(v) for v in s["reminder_time"].split(":")]
        due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if now >= due and s.get("last_reminder") != now.date().isoformat():
            s["last_reminder"] = now.date().isoformat()
            self.store.save()
            # Like Pixa: a single daily nudge, skipped when every log is already filled.
            pending = [l for l in self.store.logs_for_year(now.year) if not self.store.day_keys(l, today())]
            if pending:
                self.send_reminder()
        return True

    def send_reminder(self, test=False):
        title, body = "Log reminder", "Did you fill out your logs today?"
        n = Gio.Notification.new(title)
        n.set_body(body)
        n.set_default_action("app.open")
        n.set_icon(Gio.ThemedIcon.new("pixa-desktop"))
        try:
            self.send_notification("daily-reminder", n)
        except Exception:
            if shutil.which("notify-send"):
                subprocess.Popen(["notify-send", "-a", "Pixa", "-i", "pixa-desktop", title, body])
        if test and self.window:
            self.window.show_toast("Notification sent")


def main(argv=None):
    app = PixaApp()
    return app.run(argv if argv is not None else sys.argv)
