"""The desktop widget: a borderless card that sits on the desktop below other windows.

Drag it anywhere to move it (position is remembered), click a pixel to fill that day,
right-click for options. Each widget shows one log, like Pixa's home-screen widgets.
"""

import datetime as dt

from gi.repository import Gdk, GLib, Gtk

from .day_editor import PopupEditor
from .drawing import THEMES, GridLayout, draw_pixel, day_colors, rounded_rect, set_color, text
from .stats import MONTH_NAMES
from .store import today

SIZES = {
    # name: (card width, card height, label)
    "small": (172, 172, "Small — today"),
    "medium": (340, 172, "Medium — last 6 months"),
    "large": (520, 196, "Large — whole year, last 5 days"),
    "year": (330, 600, "Year — full year in pixels"),
}
SHADOW = 14  # transparent margin for the soft shadow


def window_months(size, now):
    if size == "medium":
        out = []
        for i in range(5, -1, -1):
            m = now.month - i
            y = now.year
            if m <= 0:
                m += 12
                y -= 1
            out.append((y, m))
        return out
    return [(now.year, m) for m in range(1, 13)]


def window_days(now):
    """Five rows ending today (Pixa's widget shows 23-27 when today is the 27th)."""
    end = max(now.day, 5)
    return list(range(end - 4, end + 1))


class DesktopWidget(Gtk.Window):
    def __init__(self, app, config):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app, self.store = app, app.store
        self.wid = config["id"]
        self.theme = app.theme
        self.set_title("Pixa widget")
        self.set_wmclass("pixa-desktop-widget", "pixa-desktop-widget")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_below(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.stick()
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual and self.get_screen().is_composited():
            self.set_visual(visual)
        self.composited = bool(visual) and self.get_screen().is_composited()

        self.area = Gtk.DrawingArea()
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                             Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.area.connect("draw", self._draw)
        self.area.connect("button-press-event", self._press)
        self.area.connect("button-release-event", self._release)
        self.area.connect("motion-notify-event", self._motion)
        self.area.connect("leave-notify-event", self._leave)
        self.add(self.area)
        self.connect("configure-event", self._configured)
        self._press_at = None
        self._hover = None
        self._save_src = None
        self._editor = None
        self.layout = None
        self.apply_size()
        if config.get("x") is not None and config.get("y") is not None:
            self.move(config["x"], config["y"])
        else:
            self.move(*self._default_position())
        self.show_all()
        GLib.timeout_add_seconds(60, self._tick)

    # ---------- config helpers ----------
    @property
    def config(self):
        for w in self.store.widgets():
            if w["id"] == self.wid:
                return w
        return {}

    @property
    def log(self):
        log = self.store.log(self.config.get("log_id"))
        if log is None:
            # Fall back to a log for the current year so the widget never shows nothing.
            logs = self.store.logs_for_year(today().year) or self.store.logs
            log = logs[0] if logs else None
        return log

    def _default_position(self):
        geo = self.get_screen().get_display().get_primary_monitor() or \
            self.get_screen().get_display().get_monitor(0)
        g = geo.get_geometry()
        index = [w["id"] for w in self.store.widgets()].index(self.wid) if self.wid in \
            [w["id"] for w in self.store.widgets()] else 0
        w, h = self.get_size()
        return g.x + g.width - w - 40, g.y + 60 + index * (h + 10)

    def apply_size(self):
        cw, ch = SIZES.get(self.config.get("size", "medium"), SIZES["medium"])[:2]
        self.area.set_size_request(cw + 2 * SHADOW, ch + 2 * SHADOW)
        self.resize(cw + 2 * SHADOW, ch + 2 * SHADOW)

    def refresh(self, what=None):
        self.theme = self.app.theme
        if what == "widgets":
            self.apply_size()
        self.area.queue_draw()

    def _tick(self):
        # Roll over to a new day without needing a restart.
        self.area.queue_draw()
        return True

    # ---------- drawing ----------
    def _draw(self, area, cr):
        t = THEMES[self.theme]
        size = self.config.get("size", "medium")
        cw, ch = SIZES.get(size, SIZES["medium"])[:2]
        x0 = y0 = SHADOW
        cr.save()
        cr.set_operator(0)  # CLEAR
        cr.paint()
        cr.restore()
        if self.composited:
            for i in range(SHADOW, 0, -2):
                rounded_rect(cr, x0 - i / 2, y0 - i / 2 + 3, cw + i, ch + i, 22 + i / 2)
                set_color(cr, (0, 0, 0, t["shadow"][3] / SHADOW * 0.9))
                cr.fill()
        else:
            set_color(cr, t["bg"])
            cr.paint()
        rounded_rect(cr, x0, y0, cw, ch, 22)
        set_color(cr, t["card"])
        cr.fill()

        log = self.log
        now = today()
        self.layout = None
        if log is None:
            text(cr, "Pixa", x0 + 18, y0 + 34, 17, t["text"], weight="bold")
            text(cr, "Right-click → Open Pixa", x0 + 18, y0 + 62, 12, t["sub"])
            text(cr, "to create your first log.", x0 + 18, y0 + 80, 12, t["sub"])
            return
        title = log["title"]
        text(cr, title if len(title) < 30 else title[:28] + "…", x0 + 18, y0 + 32, 16, t["text"], weight="bold")
        if log["year"] != now.year:
            text(cr, str(log["year"]), x0 + cw - 18, y0 + 32, 12, t["sub"], align="right")

        if size == "small":
            self._draw_small(cr, log, t, x0, y0, cw, ch, now)
            return
        if size == "year":
            months, days = list(range(1, 13)), list(range(1, 32))
            gx, gy, gw, gh = x0 + 12, y0 + 46, cw - 24, ch - 58
            g = GridLayout(log["year"], months, days, gx, gy, gw, gh)
            g.x0 = gx + (gw - g.width) / 2
        else:
            months = window_months(size, now) if log["year"] == now.year else \
                [(log["year"], m) for m in (range(7, 13) if size == "medium" else range(1, 13))]
            days = window_days(now) if log["year"] == now.year else list(range(27, 32))
            gx, gy, gw, gh = x0 + 14, y0 + 44, cw - 28, ch - 56
            g = GridLayout(log["year"], months, days, gx, gy, gw, gh, square=False)
            g.x0 = gx + (gw - g.width) / 2
        g.draw(cr, log, t, now, highlight=log.get("highlight"), hover=self._hover)
        self.layout = g

    def _draw_small(self, cr, log, t, x0, y0, cw, ch, now):
        size = 74
        x, y = x0 + 18, y0 + 50
        colors = day_colors(log, now, log.get("highlight")) if log["year"] == now.year else []
        draw_pixel(cr, x, y, size, size, colors, t["empty"], radius=16,
                   outline=t["outline"] if self._hover == now else None, outline_w=2)
        text(cr, now.strftime("%a"), x + size + 14, y + 22, 13, t["sub"])
        text(cr, str(now.day), x + size + 14, y + 52, 30, t["text"], weight="bold")
        text(cr, MONTH_NAMES[now.month - 1][:3], x + size + 14, y + 72, 13, t["sub"])
        # Last seven days strip under the big square.
        cell, gap = 16, 4
        sx = x0 + (cw - (7 * cell + 6 * gap)) / 2
        for i in range(7):
            d = now - dt.timedelta(days=6 - i)
            c = day_colors(log, d) if d.year == log["year"] else []
            draw_pixel(cr, sx + i * (cell + gap), y0 + ch - 30, cell, cell, c, t["empty"],
                       outline=t["outline"] if d == now else None, outline_w=1.4)
        self._small_rect = (x, y, size, size)

    # ---------- interaction ----------
    def _date_at(self, x, y):
        size = self.config.get("size", "medium")
        if size == "small":
            r = getattr(self, "_small_rect", None)
            if r and r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]:
                return today()
            return None
        if self.layout:
            d = self.layout.date_at(x, y)
            log = self.log
            if d and log and d.year == log["year"]:
                return d
        return None

    def _press(self, area, ev):
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return False
        if ev.button == 3:
            self._menu(ev)
            return True
        if ev.button == 1:
            self._press_at = (ev.x, ev.y, ev.x_root, ev.y_root, ev.time)
        return True

    def _motion(self, area, ev):
        if self._press_at and ev.state & Gdk.ModifierType.BUTTON1_MASK:
            px, py, rx, ry, t = self._press_at
            if abs(ev.x - px) + abs(ev.y - py) > 5 and not self.config.get("locked"):
                self._press_at = None
                self.begin_move_drag(1, int(rx), int(ry), t)
            return True
        d = self._date_at(ev.x, ev.y)
        if d != self._hover:
            self._hover = d
            self.area.queue_draw()
        return False

    def _leave(self, *_):
        if self._hover:
            self._hover = None
            self.area.queue_draw()

    def _release(self, area, ev):
        if ev.button != 1 or not self._press_at:
            return False
        self._press_at = None
        d = self._date_at(ev.x, ev.y)
        log = self.log
        if d and log:
            if d > today():
                return True
            self.open_editor(log, d, ev.x_root + 12, ev.y_root - 40)
        elif ev.type == Gdk.EventType.BUTTON_RELEASE and log is not None and ev.y < SHADOW + 44:
            self.app.show_main(log_id=log["id"])
        return True

    def open_editor(self, log, day, x, y):
        if self._editor:
            self._editor.close()
        self._editor = PopupEditor(self.store, log, [day], self, x, y, self.theme,
                                   on_closed=lambda: setattr(self, "_editor", None))
        self._editor.present()

    def _configured(self, *_):
        if self._save_src:
            GLib.source_remove(self._save_src)
        self._save_src = GLib.timeout_add(600, self._save_position)
        return False

    def _save_position(self):
        self._save_src = None
        x, y = self.get_position()
        cfg = self.config
        if cfg and (cfg.get("x"), cfg.get("y")) != (x, y):
            self.store.update_widget(self.wid, notify=False, x=x, y=y)
        return False

    def _menu(self, ev):
        menu = Gtk.Menu()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda *_: cb())
            mi.set_sensitive(sensitive)
            menu.append(mi)
            return mi

        log = self.log
        item("Open Pixa", lambda: self.app.show_main(log_id=log["id"] if log else None))
        if log and log["year"] == today().year:
            item("Fill today…", lambda: self.open_editor(log, today(), ev.x_root, ev.y_root))
        menu.append(Gtk.SeparatorMenuItem())

        logs_item = Gtk.MenuItem(label="Show log")
        sub = Gtk.Menu()
        group = None
        for year in reversed(self.store.years()):
            for l in self.store.logs_for_year(year):
                mi = Gtk.RadioMenuItem.new_with_label_from_widget(group, f"{l['title']}  ({year})")
                group = group or mi
                mi.set_active(log is not None and l["id"] == log["id"])
                mi.connect("toggled", lambda m, lid=l["id"]: m.get_active() and
                           self.store.update_widget(self.wid, log_id=lid))
                sub.append(mi)
        if not self.store.logs:
            sub.append(Gtk.MenuItem(label="(no logs yet)"))
        logs_item.set_submenu(sub)
        menu.append(logs_item)

        size_item = Gtk.MenuItem(label="Size")
        sub = Gtk.Menu()
        group = None
        for key, (_, _, label) in SIZES.items():
            mi = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = group or mi
            mi.set_active(self.config.get("size") == key)
            mi.connect("toggled", lambda m, k=key: m.get_active() and self.store.update_widget(self.wid, size=k))
            sub.append(mi)
        size_item.set_submenu(sub)
        menu.append(size_item)

        lock = Gtk.CheckMenuItem(label="Lock position")
        lock.set_active(bool(self.config.get("locked")))
        lock.connect("toggled", lambda m: self.store.update_widget(self.wid, locked=m.get_active()))
        menu.append(lock)
        menu.append(Gtk.SeparatorMenuItem())
        item("Add another widget", lambda: self.app.add_widget(log["id"] if log else None))
        item("Remove this widget", lambda: self.store.remove_widget(self.wid))
        menu.append(Gtk.SeparatorMenuItem())
        item("Quit Pixa Desktop", self.app.quit)
        menu.show_all()
        menu.popup_at_pointer(ev)
