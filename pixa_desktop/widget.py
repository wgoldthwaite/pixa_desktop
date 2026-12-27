"""The desktop widget: a borderless card that sits on the desktop below other windows.

Drag it anywhere to move it (position is remembered), click a pixel to fill that day,
right-click for options. The default view lists every log of the year with its last week;
the single-log views mirror Pixa's home-screen widgets.
"""

import datetime as dt

from gi.repository import Gdk, GLib, Gtk

from . import stats
from .day_editor import PopupEditor
from .drawing import THEMES, GridLayout, draw_pixel, day_colors, rounded_rect, set_color, text, text_width
from .stats import MONTH_NAMES
from .store import today

SIZES = {
    # name: (card width, card height, label); the list's height follows the number of logs
    "list": (380, None, "List — all your logs"),
    "small": (172, 172, "Small — today"),
    "medium": (340, 172, "Medium — last 6 months"),
    "large": (520, 196, "Large — whole year, last 5 days"),
    "year": (330, 600, "Year — full year in pixels"),
}
DEFAULT_SIZE = "list"
SHADOW = 14  # transparent margin for the soft shadow

# List view geometry
LIST_HEAD = 58  # title + date
LIST_DAYS_ROW = 18  # weekday letters above the pixel columns
LIST_ROW = 32
LIST_FOOT = 14
LIST_DAYS = 7
LIST_CELL = 20
LIST_GAP = 4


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
        self._hover = None  # (log id, day)
        self._save_src = None
        self._editor = None
        self.layout = None
        self._cells = []  # list view hit boxes: (x, y, w, h, log id, day)
        self._titles = []  # list view title hit boxes: (x, y, w, h, log id)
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
    def size(self):
        s = self.config.get("size", DEFAULT_SIZE)
        return s if s in SIZES else DEFAULT_SIZE

    @property
    def log(self):
        log = self.store.log(self.config.get("log_id"))
        if log is None:
            # Fall back to a log for the current year so the widget never shows nothing.
            logs = self.store.logs_for_year(today().year) or self.store.logs
            log = logs[0] if logs else None
        return log

    def list_logs(self):
        return self.store.logs_for_year(today().year)

    def card_size(self):
        cw, ch = SIZES[self.size][:2]
        if ch is None:
            n = max(1, len(self.list_logs()))
            ch = LIST_HEAD + LIST_DAYS_ROW + n * LIST_ROW + LIST_FOOT
        return cw, ch

    def _default_position(self):
        geo = self.get_screen().get_display().get_primary_monitor() or \
            self.get_screen().get_display().get_monitor(0)
        g = geo.get_geometry()
        ids = [w["id"] for w in self.store.widgets()]
        index = ids.index(self.wid) if self.wid in ids else 0
        w, h = self.get_size()
        return g.x + g.width - w - 40, g.y + 60 + index * (h + 10)

    def apply_size(self):
        cw, ch = self.card_size()
        self.area.set_size_request(cw + 2 * SHADOW, ch + 2 * SHADOW)
        self.resize(cw + 2 * SHADOW, ch + 2 * SHADOW)

    def refresh(self, what=None):
        self.theme = self.app.theme
        # Logs being added or removed changes the list's height.
        if what in ("widgets", "logs", "all"):
            self.apply_size()
        self.area.queue_draw()

    def _tick(self):
        # Roll over to a new day without needing a restart.
        self.area.queue_draw()
        return True

    # ---------- drawing ----------
    def _draw(self, area, cr):
        t = THEMES[self.theme]
        size = self.size
        cw, ch = self.card_size()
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

        now = today()
        self.layout = None
        if size == "list":
            self._draw_list(cr, t, x0, y0, cw, ch, now)
            return
        log = self.log
        if log is None:
            text(cr, "Pixa", x0 + 18, y0 + 34, 17, t["text"], weight="bold")
            text(cr, "Right-click → Open Pixa", x0 + 18, y0 + 62, 12, t["sub"])
            text(cr, "to create your first log.", x0 + 18, y0 + 80, 12, t["sub"])
            return
        title = log["title"]
        text(cr, title if len(title) < 30 else title[:28] + "…", x0 + 18, y0 + 32, 16, t["text"], weight="bold")
        if log["year"] != now.year:
            text(cr, str(log["year"]), x0 + cw - 18, y0 + 32, 12, t["sub"], align="right")

        hover = self._hover[1] if self._hover and self._hover[0] == log["id"] else None
        if size == "small":
            self._draw_small(cr, log, t, x0, y0, cw, ch, now, hover)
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
        g.draw(cr, log, t, now, highlight=log.get("highlight"), hover=hover)
        self.layout = g

    def _draw_list(self, cr, t, x0, y0, cw, ch, now):
        """Every log of the year: title, the last seven days (today outlined) and the current streak."""
        self._cells, self._titles = [], []
        text(cr, "Today", x0 + 18, y0 + 32, 17, t["text"], weight="bold")
        text(cr, now.strftime("%a %-d %b"), x0 + cw - 18, y0 + 32, 12, t["sub"], align="right")
        logs = self.list_logs()
        if not logs:
            text(cr, f"No logs for {now.year} yet.", x0 + 18, y0 + LIST_HEAD + 10, 12, t["sub"])
            text(cr, "Right-click → Open Pixa to create one.", x0 + 18, y0 + LIST_HEAD + 28, 12, t["sub"])
            return
        streak_w = 44
        strip_w = LIST_DAYS * LIST_CELL + (LIST_DAYS - 1) * LIST_GAP
        sx = x0 + cw - 18 - streak_w - strip_w
        days = [now - dt.timedelta(days=LIST_DAYS - 1 - i) for i in range(LIST_DAYS)]
        ly = y0 + LIST_HEAD
        for i, d in enumerate(days):
            cx = sx + i * (LIST_CELL + LIST_GAP) + LIST_CELL / 2
            text(cr, d.strftime("%a")[0], cx, ly + 7, 9.5, t["text"] if d == now else t["sub"],
                 weight="bold" if d == now else "normal", align="center", valign="middle")
        title_w = sx - (x0 + 18) - 10
        for r, log in enumerate(logs):
            ry = ly + LIST_DAYS_ROW + r * LIST_ROW
            cy = ry + (LIST_ROW - LIST_CELL) / 2
            title = log["title"]
            while len(title) > 1 and text_width(cr, title, 13) > title_w:
                title = title[:-2] + "…"
            text(cr, title, x0 + 18, cy + LIST_CELL / 2, 13, t["text"], valign="middle")
            self._titles.append((x0 + 10, ry, title_w + 8, LIST_ROW, log["id"]))
            for i, d in enumerate(days):
                x = sx + i * (LIST_CELL + LIST_GAP)
                colors = day_colors(log, d, log.get("highlight")) if d.year == log["year"] else []
                if d == now:
                    outline = t["outline"]
                elif self._hover == (log["id"], d):
                    outline = t["sub"]
                else:
                    outline = None
                draw_pixel(cr, x, cy, LIST_CELL, LIST_CELL, colors, t["empty"], outline=outline, outline_w=1.6)
                if d.year == log["year"]:
                    self._cells.append((x, cy, LIST_CELL, LIST_CELL, log["id"], d))
            cur = stats.streaks(log)[0]
            if cur:
                text(cr, f"🔥{cur}", x0 + cw - 18, cy + LIST_CELL / 2, 12, t["text"], align="right", valign="middle")

    def _draw_small(self, cr, log, t, x0, y0, cw, ch, now, hover):
        size = 74
        x, y = x0 + 18, y0 + 50
        colors = day_colors(log, now, log.get("highlight")) if log["year"] == now.year else []
        draw_pixel(cr, x, y, size, size, colors, t["empty"], radius=16,
                   outline=t["outline"] if hover == now else None, outline_w=2)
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
    def _hit(self, x, y):
        """(log, day) under the pointer, or None."""
        size = self.size
        if size == "list":
            for cx, cy, w, h, lid, d in self._cells:
                if cx <= x <= cx + w and cy <= y <= cy + h:
                    return self.store.log(lid), d
            return None
        log = self.log
        if log is None:
            return None
        if size == "small":
            r = getattr(self, "_small_rect", None)
            if r and r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3] and log["year"] == today().year:
                return log, today()
            return None
        if self.layout:
            d = self.layout.date_at(x, y)
            if d and d.year == log["year"]:
                return log, d
        return None

    def _title_at(self, x, y):
        if self.size == "list":
            for tx, ty, w, h, lid in self._titles:
                if tx <= x <= tx + w and ty <= y <= ty + h:
                    return lid
            return None
        log = self.log
        return log["id"] if log is not None and y < SHADOW + 44 else None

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
        hit = self._hit(ev.x, ev.y)
        hover = (hit[0]["id"], hit[1]) if hit else None
        if hover != self._hover:
            self._hover = hover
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
        hit = self._hit(ev.x, ev.y)
        if hit:
            log, d = hit
            if d <= today():
                self.open_editor(log, d, ev.x_root + 12, ev.y_root - 40)
            return True
        lid = self._title_at(ev.x, ev.y)
        if lid:
            self.app.show_main(log_id=lid)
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

        is_list = self.size == "list"
        log = None if is_list else self.log
        item("Open Pixa", lambda: self.app.show_main(log_id=log["id"] if log else None))
        if log and log["year"] == today().year:
            item("Fill today…", lambda: self.open_editor(log, today(), ev.x_root, ev.y_root))
        menu.append(Gtk.SeparatorMenuItem())

        if not is_list:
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

        size_item = Gtk.MenuItem(label="View")
        sub = Gtk.Menu()
        group = None
        for key, (_, _, label) in SIZES.items():
            mi = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = group or mi
            mi.set_active(self.size == key)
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

