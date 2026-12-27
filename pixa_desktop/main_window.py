"""The full Pixa window: logs, the year grid, statistics, goals, notes, sharing and settings."""

import datetime as dt
import os

import cairo
from gi.repository import Gdk, GLib, Gtk

from . import export, stats, ui
from .day_editor import popover_editor
from .drawing import THEMES, CalendarLayout, GridLayout, bar_chart, donut, line_chart, rounded_rect, \
    set_color, stacked_bars
from .templates import TEMPLATES, template_keys
from .store import today
from .widget import SIZES


def scrolled(child, hpolicy=Gtk.PolicyType.NEVER):
    sw = Gtk.ScrolledWindow()
    sw.set_policy(hpolicy, Gtk.PolicyType.AUTOMATIC)
    sw.add(child)
    return sw


def card(child=None, padding=16):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.get_style_context().add_class("card")
    ui.pad(box, padding)
    if child:
        box.add(child)
    return box


def chart(draw, height):
    area = Gtk.DrawingArea()
    area.set_size_request(-1, height)
    area.connect("draw", lambda a, cr: draw(cr, a.get_allocated_width(), a.get_allocated_height()))
    return area


def menu_button(text_, callback, danger=False):
    b = Gtk.ModelButton()
    b.set_property("text", text_)
    b.connect("clicked", lambda *_: callback())
    if danger:
        b.get_style_context().add_class("danger")
    return b


def popover_menu(relative_to, entries):
    """entries: list of (label, callback) or None for a separator."""
    pop = Gtk.Popover()
    pop.set_relative_to(relative_to)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.set_border_width(8)
    for e in entries:
        if e is None:
            box.add(Gtk.Separator())
            continue
        lab, cb = e[0], e[1]
        box.add(menu_button(lab, cb, danger=len(e) > 2 and e[2]))
    pop.add(box)
    box.show_all()
    pop.popup()
    return pop


class Page(Gtk.Box):
    name = "page"

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.win, self.store = win, win.store
        self.set_border_width(14)

    def refresh(self, what):
        pass

    def header(self, title, back=None, extra=()):
        h = Gtk.Box(spacing=6)
        h.get_style_context().add_class("header")
        ui.pad(h, 6)
        if back:
            b = ui.IconButton("back", "Back")
            b.connect("clicked", lambda *_: back())
            h.pack_start(b, False, False, 0)
        lab = ui.label(title, ("title",))
        lab.set_ellipsize(3)
        h.pack_start(lab, True, True, 4)
        for w in extra:
            h.pack_end(w, False, False, 0)
        self.title_label = lab
        return h


# ================================================================== home

class MiniGrid(Gtk.DrawingArea):
    def __init__(self, win, log, height=190):
        super().__init__()
        self.win, self.log = win, log
        self.set_size_request(-1, height)
        self.connect("draw", self._draw)

    def _draw(self, area, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        g = GridLayout(self.log["year"], range(1, 13), range(1, 32), 0, 0, w, h, show_labels=False)
        g.x0 = (w - g.width) / 2
        g.draw(cr, self.log, THEMES[self.win.theme], today(), highlight=self.log.get("highlight"))


class HomePage(Page):
    name = "home"

    def __init__(self, win):
        super().__init__(win)
        self.year = self.store.settings.get("home_year") or today().year
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.pack_start(scrolled(self.body), True, True, 0)
        self.build()

    def refresh(self, what):
        if what in ("logs", "all") or (isinstance(what, tuple)):
            self.build()
        elif what == "settings":
            self.queue_draw()

    def set_year(self, delta):
        self.year += delta
        self.store.settings["home_year"] = self.year
        self.build()

    def build(self):
        for c in self.body.get_children():
            self.body.remove(c)
        top = Gtk.Box(spacing=8)
        top.pack_start(ui.label("My logs", ("big",)), False, False, 4)
        nav = Gtk.Box(spacing=0)
        prev = ui.IconButton("back", "Previous year", 16)
        prev.connect("clicked", lambda *_: self.set_year(-1))
        nxt = ui.IconButton("forward", "Next year", 16)
        nxt.connect("clicked", lambda *_: self.set_year(1))
        nav.add(prev)
        nav.add(ui.label(str(self.year), ("h2",)))
        nav.add(nxt)
        top.pack_start(nav, False, False, 8)
        add = ui.IconButton("plus", "New log", 22)
        add.connect("clicked", lambda b: popover_menu(b, [
            ("Blank log", self.new_blank), ("From a template…", lambda: self.win.go_tab("templates"))]))
        top.pack_end(add, False, False, 0)
        recap = ui.button(f"✨ {self.year} recap", ("pill",), lambda: self.win.open_recap(self.year))
        top.pack_end(recap, False, False, 0)
        self.body.add(top)

        logs = self.store.logs_for_year(self.year)
        nxt_year = self.year + 1
        if logs and not self.store.logs_for_year(nxt_year) and (today().year > self.year or today().month == 12):
            banner = card(padding=14)
            row = Gtk.Box(spacing=10)
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.add(ui.label(f"Start {nxt_year} with a fresh canvas", ("h2",)))
            col.add(ui.label(f"Create new logs for {nxt_year} with the same keys as this year.", ("sub",), wrap=True))
            row.pack_start(col, True, True, 0)
            row.pack_end(ui.button(f"Create {nxt_year} logs", ("primary",), self.fresh_year), False, False, 0)
            banner.add(row)
            self.body.add(banner)

        if not logs:
            empty = card(padding=28)
            empty.add(ui.label("No logs for this year yet", ("h2",), xalign=0.5))
            empty.add(ui.label("A log is anything you want to follow through the year: your mood, a habit,\n"
                               "books read, workouts, sleep… Every day becomes one colored pixel.",
                               ("sub",), xalign=0.5, wrap=True))
            row = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
            row.add(ui.button("Blank log", ("primary",), self.new_blank))
            row.add(ui.button("Browse templates", ("pill",), lambda: self.win.go_tab("templates")))
            empty.add(row)
            self.body.add(empty)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(4)
        flow.set_min_children_per_line(1)
        flow.set_homogeneous(True)
        flow.set_row_spacing(12)
        flow.set_column_spacing(12)
        for log in logs:
            flow.add(self.log_card(log))
        self.body.add(flow)
        self.body.show_all()

    def log_card(self, log):
        btn = Gtk.Button()
        btn.get_style_context().add_class("cardbtn")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(14)
        head = Gtk.Box(spacing=6)
        t = ui.label(log["title"], ("h2",))
        t.set_ellipsize(3)
        head.pack_start(t, True, True, 0)
        more = ui.IconButton("more", "Log options", 16, "sub")
        more.connect("clicked", lambda b: self.log_menu(b, log))
        head.pack_end(more, False, False, 0)
        box.add(head)
        box.add(MiniGrid(self.win, log))
        done, total = stats.completion(log, *stats.year_bounds(log["year"]))
        cur, _, _ = stats.streaks(log)
        foot = f"{done} days logged"
        if total:
            foot += f" · {100 * done / total:.0f}%"
        if cur:
            foot += f" · 🔥 {cur}"
        box.add(ui.label(foot, ("sub", "small")))
        btn.add(box)
        btn.set_size_request(230, -1)
        btn.connect("clicked", lambda *_: self.win.open_log(log["id"]))
        return btn

    def log_menu(self, anchor, log):
        lid = log["id"]
        popover_menu(anchor, [
            ("Open", lambda: self.win.open_log(lid)),
            ("Statistics", lambda: self.win.open_stats(lid)),
            ("Show on desktop", lambda: self.win.app.add_widget(lid)),
            None,
            ("Move left", lambda: self.store.move_log(lid, -1)),
            ("Move right", lambda: self.store.move_log(lid, 1)),
            ("Duplicate", lambda: self.store.duplicate_log(lid)),
            None,
            ("Delete log", lambda: self.win.delete_log(lid), True),
        ])

    def new_blank(self):
        title = ui.text_dialog(self.win, "New log", "What do you want to track? (emoji welcome)")
        if title:
            log = self.store.create_log(title, self.year)
            self.win.open_log(log["id"])

    def fresh_year(self):
        for log in list(self.store.logs_for_year(self.year)):
            self.store.duplicate_log(log["id"], year=self.year + 1)
        self.set_year(1)
        self.win.show_toast(f"Created {len(self.store.logs_for_year(self.year))} logs for {self.year}")


# ================================================================== log page

class PixelCanvas(Gtk.DrawingArea):
    """Year grid or calendar for a log, with click-to-edit and drag-to-select."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.layout = None
        self.selection = set()
        self.hover = None
        self._dragging = False
        self._adding = False
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("motion-notify-event", self._motion)
        self.connect("button-release-event", self._release)
        self.connect("leave-notify-event", lambda *_: self._set_hover(None))
        self.connect("size-allocate", self._allocated)
        self._last_w = 0

    @property
    def log(self):
        return self.page.log

    @property
    def mode(self):
        return self.log.get("view", "year")

    def build_layout(self, w, h):
        log = self.log
        if self.mode == "calendar":
            cl = CalendarLayout(log["year"], range(1, 13), self.page.store.settings["week_start"], 0, 0,
                                min(w, 420), max_cell=46)
            cl.x0 = (w - cl.width) / 2
            return cl
        g = GridLayout(log["year"], range(1, 13), range(1, 32), 0, 0, w, h, max_cell=40)
        g.x0 = (w - g.width) / 2
        return g

    def _allocated(self, _w, alloc):
        if self.mode == "calendar" and alloc.width != self._last_w:
            self._last_w = alloc.width
            lay = self.build_layout(alloc.width, alloc.height)
            GLib.idle_add(self.set_size_request, -1, int(lay.height) + 10)

    def _draw(self, area, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        self.layout = self.build_layout(w, h)
        self.layout.draw(cr, self.log, THEMES[self.page.win.theme], today(), highlight=self.log.get("highlight"),
                         selection=self.selection, hover=self.hover)

    def rect_of(self, day):
        lay = self.layout
        if isinstance(lay, GridLayout):
            return lay.cell_rect(day.month - 1, day.day - 1)
        for block in lay.blocks:
            if block[0] == day.month:
                return lay.cell_rect(block, day.day - 1)
        return (0, 0, 1, 1)

    def _set_hover(self, d):
        if d != self.hover:
            self.hover = d
            self.queue_draw()

    def _press(self, _a, ev):
        if ev.type != Gdk.EventType.BUTTON_PRESS or not self.layout:
            return False
        d = self.layout.date_at(ev.x, ev.y)
        if not d:
            return False
        if ev.button == 3:
            self.selection = {d}
            self.page.edit_days([d])
            return True
        if ev.button != 1:
            return False
        self._adding = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        if self._adding:
            # Ctrl+click builds a set of days; a plain click inside the set fills them all.
            self.selection ^= {d}
        elif not (d in self.selection and len(self.selection) > 1):
            self.selection = {d}
        self._dragging = True
        self.queue_draw()
        return True

    def _motion(self, _a, ev):
        if not self.layout:
            return False
        d = self.layout.date_at(ev.x, ev.y)
        if self._dragging and d and d not in self.selection:
            self.selection.add(d)
            self.queue_draw()
        self._set_hover(d)
        return False

    def _release(self, _a, ev):
        if ev.button != 1 or not self._dragging:
            return False
        self._dragging = False
        if self._adding:
            n = len(self.selection)
            self.page.win.show_toast(f"{n} day{'s' if n != 1 else ''} selected — click one of them to fill all")
        elif self.selection:
            self.page.edit_days(sorted(self.selection))
        return True

    def clear_selection(self):
        self.selection = set()
        self.queue_draw()


class LogPage(Page):
    name = "log"

    def __init__(self, win, log_id):
        super().__init__(win)
        self.log_id = log_id
        self.undo_btn = ui.IconButton("undo", "Undo (Ctrl+Z)")
        self.undo_btn.connect("clicked", lambda *_: self.store.undo(self.log_id))
        self.view_btn = ui.IconButton("calendar", "Switch between year and calendar view")
        self.view_btn.connect("clicked", lambda *_: self.toggle_view())
        stats_btn = ui.IconButton("stats", "Statistics")
        stats_btn.connect("clicked", lambda *_: self.win.open_stats(self.log_id))
        more = ui.IconButton("more", "More")
        more.connect("clicked", lambda b: self.more_menu(b))
        tools = Gtk.Box(spacing=0)
        tools.get_style_context().add_class("toolbar")
        for b in (self.undo_btn, self.view_btn, stats_btn, more):
            tools.add(b)
        head = self.header(self.log["title"], back=lambda: self.win.go_tab("home"), extra=(tools,))
        self.title_label.set_tooltip_text("Rename from the ⋯ menu")
        self.pack_start(head, False, False, 0)

        self.highlight_bar = Gtk.Revealer()
        self.pack_start(self.highlight_bar, False, False, 0)

        body = Gtk.Box(spacing=10)
        overlay = Gtk.Overlay()
        main = card(padding=12)
        self.canvas = PixelCanvas(self)
        self.canvas_scroller = scrolled(self.canvas)
        main.pack_start(self.canvas_scroller, True, True, 0)
        overlay.add(main)
        self.fab = Gtk.Button()
        self.fab.get_style_context().add_class("primary")
        self.fab.add(ui.label("＋  Fill today"))
        self.fab.set_halign(Gtk.Align.END)
        self.fab.set_valign(Gtk.Align.END)
        self.fab.set_margin_end(16)
        self.fab.set_margin_bottom(16)
        self.fab.connect("clicked", lambda *_: self.edit_days([today()]))
        overlay.add_overlay(self.fab)
        body.pack_start(overlay, True, True, 0)

        self.keys_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.keys_box.set_border_width(8)
        kc = card(padding=4)
        kc.set_size_request(124, -1)
        kc.pack_start(scrolled(self.keys_box), True, True, 0)
        body.pack_start(kc, False, False, 0)
        self.pack_start(body, True, True, 0)
        self.connect("key-press-event", self._key)
        self.refresh(None)

    @property
    def log(self):
        return self.store.log(self.log_id)

    def refresh(self, what):
        log = self.log
        if log is None:
            self.win.go_tab("home")
            return
        if what not in (None, "all", "logs", "settings") and what != ("log", self.log_id):
            return
        self.title_label.set_text(log["title"])
        self.undo_btn.set_sensitive(self.store.can_undo(self.log_id))
        self.view_btn.set_icon("grid" if log.get("view") == "calendar" else "calendar")
        self.fab.set_visible(log["year"] == today().year)
        self.build_keys()
        self.build_highlight()
        self.canvas._last_w = 0
        if log.get("view") != "calendar":
            self.canvas.set_size_request(-1, -1)
        self.canvas.queue_resize()
        self.canvas.queue_draw()

    def build_highlight(self):
        log = self.log
        for c in self.highlight_bar.get_children():
            self.highlight_bar.remove(c)
        key = self.store.key(log, log.get("highlight")) if log.get("highlight") else None
        if key:
            row = Gtk.Box(spacing=8)
            row.get_style_context().add_class("header")
            ui.pad(row, 8)
            row.pack_start(ui.swatch(key["color"], 16), False, False, 4)
            n = stats.counts(log, *stats.year_bounds(log["year"]))[key["id"]]
            row.pack_start(ui.label(f"Highlighting “{key['name']}” — {n} days"), False, False, 0)
            row.pack_end(ui.button("Show all", ("pill",),
                                   lambda: self.store.update_log(self.log_id, highlight=None)), False, False, 0)
            self.highlight_bar.add(row)
            row.show_all()
        self.highlight_bar.set_reveal_child(key is not None)

    def build_keys(self):
        for c in self.keys_box.get_children():
            self.keys_box.remove(c)
        log = self.log
        counts = stats.counts(log, *stats.year_bounds(log["year"]))
        for k in log["keys"]:
            b = Gtk.Button()
            b.get_style_context().add_class("flat")
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            lab = ui.label(k["name"], xalign=0.5)
            lab.set_line_wrap(True)
            lab.set_max_width_chars(12)
            lab.set_justify(Gtk.Justification.CENTER)
            col.add(lab)
            sw = ui.swatch(k["color"], 26, outline=THEMES[self.win.theme]["outline"]
                           if log.get("highlight") == k["id"] else None)
            sw.set_halign(Gtk.Align.CENTER)
            col.add(sw)
            col.add(ui.label(str(counts[k["id"]]), ("sub", "small"), xalign=0.5))
            b.add(col)
            b.set_tooltip_text(f"{k['name']}: {counts[k['id']]} days — click for options")
            b.connect("clicked", lambda btn, kid=k["id"]: self.key_menu(btn, kid))
            self.keys_box.add(b)
        add = ui.IconButton("plus", "Add a key", 22)
        add.set_halign(Gtk.Align.CENTER)
        add.connect("clicked", lambda *_: self.add_key())
        self.keys_box.add(add)
        if not log["keys"]:
            hint = ui.label("press + to create your own keys", ("sub", "small"), xalign=0.5, wrap=True)
            hint.set_justify(Gtk.Justification.CENTER)
            self.keys_box.add(hint)
        self.keys_box.show_all()

    def key_menu(self, anchor, key_id):
        log = self.log
        highlighted = log.get("highlight") == key_id
        popover_menu(anchor, [
            ("Show all keys" if highlighted else "Highlight",
             lambda: self.store.update_log(self.log_id, highlight=None if highlighted else key_id)),
            ("Edit…", lambda: self.edit_key(key_id)),
            ("Move up", lambda: self.store.move_key(self.log_id, key_id, -1)),
            ("Move down", lambda: self.store.move_key(self.log_id, key_id, 1)),
            None,
            ("Delete key", lambda: self.delete_key(key_id), True),
        ])

    def add_key(self):
        r = ui.key_dialog(self.win)
        if r:
            self.store.add_key(self.log_id, *r)

    def edit_key(self, key_id):
        k = self.store.key(self.log, key_id)
        r = ui.key_dialog(self.win, k["name"], k["color"], "Edit key")
        if r:
            self.store.update_key(self.log_id, key_id, *r)

    def delete_key(self, key_id):
        k = self.store.key(self.log, key_id)
        if ui.confirm(self.win, "Delete key?", f"“{k['name']}” will be removed from every day it colors."):
            self.store.delete_key(self.log_id, key_id)

    def toggle_view(self):
        self.store.update_log(self.log_id, view="year" if self.log.get("view") == "calendar" else "calendar")
        if self.log.get("view") == "calendar":
            GLib.timeout_add(80, self.scroll_to_today)

    def scroll_to_today(self):
        lay = self.canvas.layout
        if isinstance(lay, CalendarLayout) and today().year == self.log["year"]:
            adj = self.canvas_scroller.get_vadjustment()
            adj.set_value(max(0, lay.month_top(today().month) - 20))
        return False

    def edit_days(self, days):
        log = self.log
        days = [d for d in days if d.year == log["year"]]
        if not days:
            return
        if self.log.get("view") == "calendar":
            self.scroll_to_day(days[0])
        rect = self.canvas.rect_of(days[0]) if self.canvas.layout else (0, 0, 1, 1)
        self.canvas.selection = set(days)
        self.canvas.queue_draw()
        popover_editor(self.store, log, days, self.canvas, rect, on_closed=self.canvas.clear_selection)

    def scroll_to_day(self, day):
        lay = self.canvas.layout
        if isinstance(lay, CalendarLayout):
            adj = self.canvas_scroller.get_vadjustment()
            y = self.canvas.rect_of(day)[1]
            if not adj.get_value() <= y <= adj.get_value() + adj.get_page_size() - lay.cell:
                adj.set_value(max(0, y - adj.get_page_size() / 3))

    def open_day(self, day):
        GLib.timeout_add(150, lambda: (self.edit_days([day]), False)[1])

    def _key(self, _w, ev):
        if ev.state & Gdk.ModifierType.CONTROL_MASK and ev.keyval in (Gdk.KEY_z, Gdk.KEY_Z):
            self.store.undo(self.log_id)
            return True
        return False

    def more_menu(self, anchor):
        lid = self.log_id
        log = self.log
        popover_menu(anchor, [
            ("Rename log…", self.rename),
            ("Notes", lambda: self.win.open_notes(lid)),
            ("Goals", lambda: self.win.open_goals(lid)),
            ("Highlight a key…", lambda: self.highlight_menu(anchor)),
            None,
            ("Share as image…", lambda: ShareDialog(self.win, lid).run_and_close()),
            ("Export to Excel…", lambda: self.win.export(lid, "xlsx")),
            ("Export to PDF…", lambda: self.win.export(lid, "pdf")),
            ("Export to CSV…", lambda: self.win.export(lid, "csv")),
            None,
            ("Show on desktop", lambda: self.win.app.add_widget(lid)),
            ("Duplicate log", lambda: self.win.open_log(self.store.duplicate_log(lid)["id"])),
            (f"Start {log['year'] + 1} with these keys",
             lambda: self.win.open_log(self.store.duplicate_log(lid, year=log["year"] + 1)["id"])),
            None,
            ("Delete log", lambda: self.win.delete_log(lid), True),
        ])

    def highlight_menu(self, anchor):
        log = self.log
        entries = [(k["name"], lambda kid=k["id"]: self.store.update_log(self.log_id, highlight=kid))
                   for k in log["keys"]]
        if log.get("highlight"):
            entries.append(("Show all keys", lambda: self.store.update_log(self.log_id, highlight=None)))
        popover_menu(anchor, entries or [("Add keys first", lambda: None)])

    def rename(self):
        t = ui.text_dialog(self.win, "Rename log", "Log title", self.log["title"])
        if t:
            self.store.update_log(self.log_id, title=t)


# ================================================================== statistics

class StatsPage(Page):
    name = "stats"

    def __init__(self, win, log_id):
        super().__init__(win)
        self.log_id = log_id
        self.period = "year"
        y = self.log["year"]
        ref = today() if today().year == y else dt.date(y, 12, 31)
        self.ref = ref
        self.pack_start(self.header("Statistics", back=lambda: self.win.open_log(log_id)), False, False, 0)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.pack_start(scrolled(self.body), True, True, 0)
        self.build()

    @property
    def log(self):
        return self.store.log(self.log_id)

    def refresh(self, what):
        if self.log is None:
            self.win.go_tab("home")
        elif what in ("all", "settings", ("log", self.log_id)):
            self.build()

    def bounds(self):
        if self.period == "month":
            return stats.month_bounds(self.ref.year, self.ref.month)
        if self.period == "week":
            return stats.week_bounds(self.ref, self.store.settings["week_start"])
        return stats.year_bounds(self.log["year"])

    def shift(self, delta):
        y = self.log["year"]
        if self.period == "month":
            m = self.ref.month + delta
            if 1 <= m <= 12:
                self.ref = dt.date(y, m, 1)
        elif self.period == "week":
            r = self.ref + dt.timedelta(days=7 * delta)
            if r.year == y:
                self.ref = r
        self.build()

    def set_period(self, p):
        self.period = p
        self.build()

    def build(self):
        log = self.log
        t = THEMES[self.win.theme]
        self.title_label.set_text(f"Statistics · {log['title']}")
        for c in self.body.get_children():
            self.body.remove(c)
        start, end = self.bounds()

        seg = Gtk.Box(spacing=6)
        for p, lab in (("year", "Year"), ("month", "Month"), ("week", "Week")):
            b = ui.button(lab, ("pill",) + (("active",) if p == self.period else ()),
                          lambda p=p: self.set_period(p))
            seg.add(b)
        nav = Gtk.Box()
        if self.period != "year":
            prev = ui.IconButton("back", "Previous", 16)
            prev.connect("clicked", lambda *_: self.shift(-1))
            nav.add(prev)
        nav.add(ui.label(stats.period_label(self.period, start), ("h2",)))
        if self.period != "year":
            nxt = ui.IconButton("forward", "Next", 16)
            nxt.connect("clicked", lambda *_: self.shift(1))
            nav.add(nxt)
        seg.pack_end(nav, False, False, 0)
        self.body.add(seg)

        done, total = stats.completion(log, start, end)
        cur, longest, longest_end = stats.streaks(log)
        counts = stats.counts(log, start, end)
        top = max(log["keys"], key=lambda k: counts[k["id"]], default=None)
        tiles = Gtk.Box(spacing=10, homogeneous=True)
        for big, small in (
            (f"{done}", f"days logged of {total}" if total else "days logged"),
            (f"{100 * done / total:.0f}%" if total else "—", "completion"),
            (f"{cur}", "current streak 🔥"),
            (f"{longest}", "longest streak" + (f" · ended {longest_end.strftime('%-d %b')}"
                                               if longest_end and longest_end != today() and longest_end < today()
                                               and cur != longest else "")),
        ):
            c = card(padding=14)
            c.add(ui.label(big, ("big",)))
            c.add(ui.label(small, ("sub", "small"), wrap=True))
            tiles.add(c)
        self.body.add(tiles)

        if not log["keys"]:
            self.body.add(card(ui.label("Add keys to this log to see statistics.", ("sub",))))
            self.body.show_all()
            return

        if top and counts[top["id"]]:
            self.body.add(card(ui.label(
                f"Most logged this {self.period}: <b>{GLib.markup_escape_text(top['name'])}</b> "
                f"({counts[top['id']]} days)", markup=True)))

        # Bar + donut side by side.
        row = Gtk.Box(spacing=12, homogeneous=True)
        bars = [(k["name"], counts[k["id"]], k["color"]) for k in log["keys"]]
        c1 = card()
        c1.add(ui.label("Days per key", ("h2",)))
        c1.add(chart(lambda cr, w, h: bar_chart(cr, 0, 0, w, h, bars, t), 230))
        row.add(c1)
        c2 = card()
        c2.add(ui.label("Share", ("h2",)))
        slices = [(counts[k["id"]], k["color"]) for k in log["keys"]]
        c2.add(chart(lambda cr, w, h: donut(cr, w / 2, h / 2, min(w, h) / 2 - 38, slices, t), 230))
        row.add(c2)
        self.body.add(row)

        legend = Gtk.FlowBox()
        legend.set_selection_mode(Gtk.SelectionMode.NONE)
        legend.set_max_children_per_line(6)
        shares = stats.shares(counts)
        for k in log["keys"]:
            b = Gtk.Box(spacing=6)
            b.add(ui.swatch(k["color"], 14))
            b.add(ui.label(f"{k['name']}  {counts[k['id']]} · {shares[k['id']]:.1f}%", ("small",)))
            legend.add(b)
        self.body.add(card(legend, padding=10))

        if self.period == "year":
            monthly = stats.monthly(log)
            c = card()
            c.add(ui.label("Your year", ("h2",)))
            c.add(ui.label("Days per key, month by month", ("sub", "small")))
            series = [(k["color"], monthly[k["id"]]) for k in log["keys"]]
            c.add(chart(lambda cr, w, h: line_chart(cr, 0, 0, w, h, series, stats.MONTH_ABBR, t), 220))
            self.body.add(c)

            ms = stats.monthly_share(log)
            c = card()
            c.add(ui.label("Trends", ("h2",)))
            c.add(ui.label("How your mix of keys changes over time (share of each month)", ("sub", "small")))
            series = [(k["color"], ms[k["id"]]) for k in log["keys"]]
            c.add(chart(lambda cr, w, h: line_chart(cr, 0, 0, w, h, series, stats.MONTH_ABBR, t, percent=True), 200))
            grid = Gtk.Grid(column_spacing=18, row_spacing=6)
            for i, head in enumerate(["", "last 30 days", "30 days before", "change"]):
                grid.attach(ui.label(head, ("sub", "small")), i, 0, 1, 1)
            for r, k in enumerate(log["keys"], start=1):
                a, b = stats.trend(log, k["id"])
                kb = Gtk.Box(spacing=6)
                kb.add(ui.swatch(k["color"], 12))
                kb.add(ui.label(k["name"]))
                grid.attach(kb, 0, r, 1, 1)
                grid.attach(ui.label(str(a)), 1, r, 1, 1)
                grid.attach(ui.label(str(b)), 2, r, 1, 1)
                diff = a - b
                arrow = "▲" if diff > 0 else ("▼" if diff < 0 else "—")
                grid.attach(ui.label(f"{arrow} {abs(diff) if diff else ''}"), 3, r, 1, 1)
            c.add(grid)
            self.body.add(c)

        wd = stats.weekday(log, start, end, self.store.settings["week_start"])
        c = card()
        c.add(ui.label("By weekday", ("h2",)))
        series = [(k["color"], wd[k["id"]]) for k in log["keys"]]
        labels = stats.weekday_labels(self.store.settings["week_start"])
        c.add(chart(lambda cr, w, h: stacked_bars(cr, 0, 0, w, h, labels, series, t), 190))
        self.body.add(c)

        c = card()
        c.add(ui.label("Highs, lows & streaks", ("h2",)))
        grid = Gtk.Grid(column_spacing=18, row_spacing=6)
        for i, head in enumerate(["", "days", "current streak", "longest streak", "best month", "lowest month"]):
            grid.attach(ui.label(head, ("sub", "small")), i, 0, 1, 1)
        yc = stats.counts(log, *stats.year_bounds(log["year"]))
        for r, k in enumerate(log["keys"], start=1):
            kc, kl, _ = stats.streaks(log, k["id"])
            best, worst = stats.best_and_worst_month(log, k["id"])
            kb = Gtk.Box(spacing=6)
            kb.add(ui.swatch(k["color"], 12))
            kb.add(ui.label(k["name"]))
            grid.attach(kb, 0, r, 1, 1)
            for i, v in enumerate([yc[k["id"]], kc, kl, stats.MONTH_NAMES[best] if best is not None else "—",
                                   stats.MONTH_NAMES[worst] if worst is not None else "—"], start=1):
                grid.attach(ui.label(str(v)), i, r, 1, 1)
        c.add(grid)
        self.body.add(c)

        c = card()
        head = Gtk.Box()
        head.pack_start(ui.label("Goals", ("h2",)), False, False, 0)
        head.pack_end(ui.button("Manage goals", ("pill",), lambda: self.win.open_goals(self.log_id)), False, False, 0)
        c.add(head)
        if not log["goals"]:
            c.add(ui.label("Set goals to keep yourself on track — e.g. “Gym 100 times”.", ("sub",)))
        for g in log["goals"]:
            c.add(GoalRow(self.win, log, g))
        self.body.add(c)
        self.body.show_all()


class GoalRow(Gtk.Box):
    def __init__(self, win, log, goal, actions=False):
        super().__init__(spacing=10)
        self.win = win
        n, target, achieved = stats.goal_progress(log, goal, week_start=win.store.settings["week_start"])
        self.pack_start(ui.label(goal.get("emoji") or "🎯", ("big",)), False, False, 0)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        top = Gtk.Box()
        top.pack_start(ui.label(goal["title"], ("h2",)), False, False, 0)
        top.pack_end(ui.label(f"{n} / {target}", ("h2",)), False, False, 0)
        col.add(top)
        start, _ = stats.goal_period(log, goal, week_start=win.store.settings["week_start"])
        sub = f"Achieved {achieved.strftime('%-d %b')}" if achieved else \
            f"{goal['period'].capitalize()}ly goal · {stats.period_label(goal['period'], start)}"
        col.add(ui.label(sub, ("sub", "small")))
        sw = Gtk.Box(spacing=4)
        for kid in goal.get("key_ids") or [k["id"] for k in log["keys"]]:
            k = win.store.key(log, kid)
            if k:
                sw.add(ui.swatch(k["color"], 12))
        col.add(sw)
        frac = min(1.0, n / target) if target else 0
        color = next((win.store.key(log, k)["color"] for k in goal.get("key_ids", [])
                      if win.store.key(log, k)), THEMES[win.theme]["accent"])

        def draw(cr, w, h):
            rounded_rect(cr, 0, 0, w, h, h / 2)
            set_color(cr, THEMES[win.theme]["line"])
            cr.fill()
            if frac:
                rounded_rect(cr, 0, 0, max(h, w * frac), h, h / 2)
                set_color(cr, color)
                cr.fill()
        col.add(chart(draw, 8))
        self.pack_start(col, True, True, 0)
        if actions:
            more = ui.IconButton("more", "Goal options", 16, "sub")
            more.connect("clicked", lambda b: popover_menu(b, [
                ("Edit…", lambda: win.goal_dialog(log["id"], goal)),
                ("Delete", lambda: win.store.delete_goal(log["id"], goal["id"]), True)]))
            self.pack_end(more, False, False, 0)


class GoalsPage(Page):
    name = "goals"

    def __init__(self, win, log_id):
        super().__init__(win)
        self.log_id = log_id
        add = ui.IconButton("plus", "New goal")
        add.connect("clicked", lambda *_: self.win.goal_dialog(self.log_id))
        self.pack_start(self.header("Goals", back=lambda: self.win.open_log(log_id), extra=(add,)), False, False, 0)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.pack_start(scrolled(self.body), True, True, 0)
        self.refresh("all")

    def refresh(self, what):
        log = self.store.log(self.log_id)
        if log is None:
            return self.win.go_tab("home")
        self.title_label.set_text(f"Goals · {log['title']}")
        for c in self.body.get_children():
            self.body.remove(c)
        if not log["goals"]:
            c = card(padding=24)
            c.add(ui.label("Set goals and get motivated", ("h2",), xalign=0.5))
            c.add(ui.label("Count the days that carry certain keys, per week, month or year.",
                           ("sub",), xalign=0.5))
            c.add(ui.button("Create a goal", ("primary",), lambda: self.win.goal_dialog(self.log_id)))
            self.body.add(c)
        for g in log["goals"]:
            self.body.add(card(GoalRow(self.win, log, g, actions=True)))
        self.body.show_all()


class NotesPage(Page):
    name = "notes"

    def __init__(self, win, log_id):
        super().__init__(win)
        self.log_id = log_id
        self.pack_start(self.header("Notes", back=lambda: self.win.open_log(log_id)), False, False, 0)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.pack_start(scrolled(self.body), True, True, 0)
        self.refresh("all")

    def refresh(self, what):
        log = self.store.log(self.log_id)
        if log is None:
            return self.win.go_tab("home")
        self.title_label.set_text(f"Notes · {log['title']}")
        for c in self.body.get_children():
            self.body.remove(c)
        entries = sorted(((d, e) for d, e in log["days"].items() if e.get("note") or e.get("photo")),
                         reverse=True)
        if not entries:
            self.body.add(card(ui.label("No notes yet. Click a day and write a few words about it.", ("sub",))))
        for d, e in entries:
            day = dt.date.fromisoformat(d)
            btn = Gtk.Button()
            btn.get_style_context().add_class("cardbtn")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.set_border_width(14)
            top = Gtk.Box(spacing=6)
            for kid in e.get("keys", []):
                k = self.store.key(log, kid)
                if k:
                    top.add(ui.swatch(k["color"], 14))
            top.add(ui.label(day.strftime("%A %-d %B"), ("h2",)))
            if e.get("photo"):
                top.pack_end(ui.label("📷", ()), False, False, 0)
            box.add(top)
            if e.get("note"):
                box.add(ui.label(e["note"], wrap=True))
            btn.add(box)
            btn.connect("clicked", lambda *_, day=day: self.win.open_log(self.log_id, day=day))
            self.body.add(btn)
        self.body.show_all()


# ================================================================== templates, recap, profile

class TemplatesPage(Page):
    name = "templates"

    def __init__(self, win):
        super().__init__(win)
        self.pack_start(self.header("Templates"), False, False, 0)
        self.pack_start(ui.label("Start from one of these, then make it yours: rename keys, change colors, add more.",
                                 ("sub",), wrap=True), False, False, 0)
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(4)
        flow.set_homogeneous(True)
        flow.set_row_spacing(12)
        flow.set_column_spacing(12)
        for tpl in TEMPLATES:
            b = Gtk.Button()
            b.get_style_context().add_class("cardbtn")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            box.set_border_width(16)
            box.add(ui.label(tpl["title"], ("h2",)))
            box.add(ui.label(tpl["description"], ("sub", "small"), wrap=True))
            sw = Gtk.FlowBox()
            sw.set_selection_mode(Gtk.SelectionMode.NONE)
            sw.set_max_children_per_line(8)
            for name, color in tpl["keys"]:
                s = ui.swatch(color, 16)
                s.set_tooltip_text(name)
                sw.add(s)
            box.add(sw)
            box.add(ui.label(", ".join(n for n, _ in tpl["keys"]), ("sub", "small"), wrap=True))
            b.add(box)
            b.set_size_request(200, -1)
            b.connect("clicked", lambda *_, tpl=tpl: self.use(tpl))
            flow.add(b)
        blank = ui.button("＋ Blank log", ("primary",), lambda: self.win.pages["home"].new_blank())
        blank.set_halign(Gtk.Align.START)
        self.pack_start(blank, False, False, 0)
        self.pack_start(scrolled(flow), True, True, 0)

    def use(self, tpl):
        year = self.win.pages["home"].year
        log = self.store.create_log(tpl["title"], year, template_keys(tpl), tpl.get("goals", ()))
        self.win.open_log(log["id"])


class RecapPage(Page):
    name = "recap"

    def __init__(self, win, year):
        super().__init__(win)
        self.year = year
        save = ui.button("Save image…", ("pill",), self.save)
        self.pack_start(self.header(f"{year} recap", back=lambda: self.win.go_tab("home"), extra=(save,)),
                        False, False, 0)
        self.area = Gtk.DrawingArea()
        self.area.connect("draw", self._draw)
        self.pack_start(self.area, True, True, 0)

    def rec(self):
        return stats.recap(self.store.logs_for_year(self.year), self.year)

    def refresh(self, what):
        self.area.queue_draw()

    def _draw(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        scale = min(w / 1080, h / 1500)
        cr.translate((w - 1080 * scale) / 2, 0)
        cr.scale(scale, scale)
        rounded_rect(cr, 0, 0, 1080, 1500, 60)
        cr.clip()
        export.render_recap(cr, self.rec(), 1080, 1500, self.win.theme)

    def save(self):
        path = ui.save_file_dialog(self.win, "Save recap card", f"pixa_recap_{self.year}.png", ["*.png"])
        if path:
            export.save_recap_png(path, self.rec(), self.win.theme)
            self.win.show_toast("Recap saved")


class ProfilePage(Page):
    name = "profile"

    def __init__(self, win):
        super().__init__(win)
        self.pack_start(self.header("Profile"), False, False, 0)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.pack_start(scrolled(self.body), True, True, 0)
        self.build()

    def refresh(self, what):
        if what in ("widgets", "logs", "all"):
            self.build()

    def row(self, parent, title, widget, sub=None):
        r = Gtk.Box(spacing=12)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        col.add(ui.label(title))
        if sub:
            col.add(ui.label(sub, ("sub", "small"), wrap=True))
        r.pack_start(col, True, True, 0)
        widget.set_valign(Gtk.Align.CENTER)
        r.pack_end(widget, False, False, 0)
        parent.add(r)

    def build(self):
        s = self.store.settings
        app = self.win.app
        for c in self.body.get_children():
            self.body.remove(c)

        c = card()
        c.add(ui.label("Notifications", ("h2",)))
        sw = Gtk.Switch()
        sw.set_active(s["reminder_enabled"])
        sw.connect("notify::active", lambda w, _p: self.store.set_setting("reminder_enabled", w.get_active()))
        self.row(c, "Daily reminder", sw, "“Did you fill out your logs today?”")
        hh, mm = [int(v) for v in s["reminder_time"].split(":")]
        tb = Gtk.Box(spacing=4)
        h = Gtk.SpinButton.new_with_range(0, 23, 1)
        m = Gtk.SpinButton.new_with_range(0, 59, 5)
        h.set_value(hh)
        m.set_value(mm)
        for sp in (h, m):
            sp.set_wrap(True)
            sp.connect("output", self._pad)
        upd = lambda *_: self.store.set_setting("reminder_time", f"{int(h.get_value()):02d}:{int(m.get_value()):02d}")
        h.connect("value-changed", upd)
        m.connect("value-changed", upd)
        tb.add(h)
        tb.add(ui.label(":"))
        tb.add(m)
        self.row(c, "Reminder time", tb)
        self.row(c, "Try it", ui.button("Send test notification", ("pill",), lambda: app.send_reminder(test=True)))
        self.body.add(c)

        c = card()
        c.add(ui.label("Preferences", ("h2",)))
        ws = Gtk.ComboBoxText()
        ws.append("0", "Monday")
        ws.append("6", "Sunday")
        ws.set_active_id(str(s["week_start"]))
        ws.connect("changed", lambda w: self.store.set_setting("week_start", int(w.get_active_id())))
        self.row(c, "Week starts on", ws, "Used by the calendar view and weekly statistics")
        th = Gtk.ComboBoxText()
        for k, v in (("light", "Light"), ("dark", "Dark"), ("system", "Follow system")):
            th.append(k, v)
        th.set_active_id(s["theme"])
        th.connect("changed", lambda w: app.set_theme(w.get_active_id()))
        self.row(c, "Appearance", th)
        auto = Gtk.Switch()
        auto.set_active(app.autostart_enabled())
        auto.connect("notify::active", lambda w, _p: app.set_autostart(w.get_active()))
        self.row(c, "Start with my computer", auto, "Shows your desktop widgets when you log in")
        self.body.add(c)

        c = card()
        head = Gtk.Box()
        head.pack_start(ui.label("Desktop widgets", ("h2",)), False, False, 0)
        head.pack_end(ui.button("＋ Add widget", ("pill",), lambda: app.add_widget(None)), False, False, 0)
        c.add(head)
        c.add(ui.label("Drag a widget to move it. Click a pixel to fill that day, a log's name to open it; "
                       "right-click for options.",
                       ("sub", "small"), wrap=True))
        if not self.store.widgets():
            c.add(ui.label("No widgets on the desktop.", ("sub",)))
        for w in self.store.widgets():
            r = Gtk.Box(spacing=8)
            logs = Gtk.ComboBoxText()
            for l in self.store.logs:
                logs.append(l["id"], f"{l['title']} ({l['year']})")
            logs.set_active_id(w.get("log_id"))
            logs.connect("changed", lambda cb, wid=w["id"]: self.store.update_widget(wid, log_id=cb.get_active_id()))
            is_list = w.get("size", "list") == "list"
            logs.set_sensitive(not is_list)
            if is_list:
                logs.set_tooltip_text("The list view shows every log of the year")
            r.pack_start(logs, True, True, 0)
            size = Gtk.ComboBoxText()
            for k, (_, _, lab) in SIZES.items():
                size.append(k, lab.split(" — ")[0])
            size.set_active_id(w.get("size", "list"))
            size.connect("changed", lambda cb, wid=w["id"]: self.store.update_widget(wid, size=cb.get_active_id()))
            r.pack_start(size, False, False, 0)
            lock = Gtk.ToggleButton(label="Locked" if w.get("locked") else "Movable")
            lock.get_style_context().add_class("pill")
            lock.set_active(bool(w.get("locked")))
            lock.connect("toggled", lambda b, wid=w["id"]: self.store.update_widget(wid, locked=b.get_active()))
            r.pack_start(lock, False, False, 0)
            rm = ui.IconButton("close", "Remove widget", 14, "sub")
            rm.connect("clicked", lambda *_, wid=w["id"]: self.store.remove_widget(wid))
            r.pack_start(rm, False, False, 0)
            c.add(r)
        self.body.add(c)

        c = card()
        c.add(ui.label("Year recap", ("h2",)))
        yr = Gtk.Box(spacing=6)
        for y in reversed(self.store.years()):
            yr.add(ui.button(str(y), ("pill",), lambda y=y: self.win.open_recap(y)))
        c.add(yr)
        self.body.add(c)

        c = card()
        c.add(ui.label("Your data", ("h2",)))
        c.add(ui.label(f"Stored on this computer in {self.store.dir}", ("sub", "small"), wrap=True))
        r = Gtk.Box(spacing=6)
        r.add(ui.button("Back up…", ("pill",), self.backup))
        r.add(ui.button("Restore backup…", ("pill",), self.restore))
        r.add(ui.button("Open data folder", ("pill",), lambda: Gtk.show_uri_on_window(
            self.win, "file://" + self.store.dir, Gdk.CURRENT_TIME)))
        c.add(r)
        self.body.add(c)

        c = card()
        c.add(ui.label("About", ("h2",)))
        c.add(ui.label("Pixa Desktop — a year-in-pixels journal for your Linux desktop. Every day is one colored "
                       "pixel; track anything with your own keys and colors. Unofficial desktop companion inspired "
                       "by the Pixa app (pixaapp.com). All features are free.", ("sub",), wrap=True))
        self.body.add(c)
        self.body.show_all()

    @staticmethod
    def _pad(spin):
        spin.set_text(f"{int(spin.get_value()):02d}")
        return True

    def backup(self):
        path = ui.save_file_dialog(self.win, "Back up Pixa data",
                                   f"pixa_backup_{today().isoformat()}.json", ["*.json"])
        if path:
            export.save_backup(path, self.store.doc)
            self.win.show_toast("Backup saved")

    def restore(self):
        path = ui.open_file_dialog(self.win, "Restore a backup", ["*.json"])
        if not path:
            return
        try:
            doc = export.load_backup(path)
        except (OSError, ValueError) as e:
            self.win.show_toast(f"Could not restore: {e}")
            return
        if ui.confirm(self.win, "Restore backup?", "This replaces all current logs with the backup.", ok="Restore"):
            # Keep the current file next to the data in case the restore was a mistake.
            export.save_backup(os.path.join(self.store.dir, "before_restore.json"), self.store.doc)
            self.store.replace_document(doc)
            self.win.app.sync_widgets()
            self.win.show_toast("Backup restored")


# ================================================================== share dialog

class ShareDialog(Gtk.Dialog):
    def __init__(self, win, log_id):
        super().__init__(title="Share", transient_for=win, modal=True)
        self.win, self.log = win, win.store.log(log_id)
        self.theme = win.theme
        ui.root_style(self)
        self.set_default_size(460, 680)
        self.mode = "year"
        self.month = today().month if today().year == self.log["year"] else 1
        self.transparent = False
        box = self.get_content_area()
        box.set_border_width(14)
        box.set_spacing(10)
        row = Gtk.Box(spacing=6)
        self.mode_btns = {}
        for m, lab in (("month", "Month"), ("year", "Year")):
            b = ui.button(lab, ("pill",), lambda m=m: self.set_mode(m))
            self.mode_btns[m] = b
            row.add(b)
        self.month_combo = Gtk.ComboBoxText()
        for i, n in enumerate(stats.MONTH_NAMES, 1):
            self.month_combo.append(str(i), n)
        self.month_combo.set_active_id(str(self.month))
        self.month_combo.connect("changed", lambda c: self.set_month(int(c.get_active_id())))
        row.add(self.month_combo)
        bg = Gtk.ComboBoxText()
        bg.append("solid", "Solid background")
        bg.append("transparent", "Transparent")
        bg.set_active_id("solid")
        bg.connect("changed", lambda c: self.set_bg(c.get_active_id() == "transparent"))
        row.pack_end(bg, False, False, 0)
        box.add(row)
        self.preview = Gtk.DrawingArea()
        self.preview.connect("draw", self._draw)
        box.pack_start(self.preview, True, True, 0)
        self.add_button("Copy image", 1)
        self.add_button("Save PNG…", 2)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self.set_mode("year")
        self.show_all()

    def set_mode(self, m):
        self.mode = m
        for k, b in self.mode_btns.items():
            ctx = b.get_style_context()
            (ctx.add_class if k == m else ctx.remove_class)("active")
        self.month_combo.set_sensitive(m == "month")
        self.preview.queue_draw()

    def set_month(self, m):
        self.month = m
        self.preview.queue_draw()

    def set_bg(self, t):
        self.transparent = t
        self.preview.queue_draw()

    def _render(self, cr, w, h):
        export.render_share(cr, self.log, w, h, self.win.theme, self.mode, self.month, self.transparent,
                            self.win.store.settings["week_start"])

    def _draw(self, area, cr):
        W, H = export.share_size(self.mode)
        w, h = area.get_allocated_width(), area.get_allocated_height()
        s = min(w / W, h / H)
        cr.translate((w - W * s) / 2, 0)
        # Checkerboard hints at transparency.
        if self.transparent:
            for yy in range(0, int(H * s), 10):
                for xx in range(0, int(W * s), 10):
                    if (xx // 10 + yy // 10) % 2:
                        cr.rectangle(xx, yy, 10, 10)
            set_color(cr, (0.5, 0.5, 0.5, 0.15))
            cr.fill()
        cr.scale(s, s)
        self._render(cr, W, H)

    def surface(self):
        W, H = export.share_size(self.mode)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self._render(cairo.Context(surf), W, H)
        return surf

    def run_and_close(self):
        while True:
            r = self.run()
            if r == 1:
                surf = self.surface()
                pb = Gdk.pixbuf_get_from_surface(surf, 0, 0, surf.get_width(), surf.get_height())
                Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(pb)
                self.win.show_toast("Image copied to the clipboard")
            elif r == 2:
                name = f"{self.log['title']}_{self.log['year']}" if self.mode == "year" else \
                    f"{self.log['title']}_{stats.MONTH_NAMES[self.month - 1]}_{self.log['year']}"
                path = ui.save_file_dialog(self, "Save image", safe_name(name) + ".png", ["*.png"])
                if path:
                    self.surface().write_to_png(path)
                    self.win.show_toast("Image saved")
            else:
                break
        self.destroy()


def safe_name(s):
    out = "".join(ch if ch.isalnum() or ch in "-_ " else "" for ch in s).strip().replace(" ", "_")
    return out or "pixa"


# ================================================================== window

class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Pixa")
        self.app, self.store = app, app.store
        self.theme = app.theme
        self.set_wmclass("pixa-desktop", "pixa-desktop")
        self.set_default_size(760, 900)
        self.set_icon_name("pixa-desktop")
        ui.root_style(self)
        self.pages = {}

        outer = Gtk.Overlay()
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        vbox.pack_start(self.stack, True, True, 0)

        nav = Gtk.Box(homogeneous=True)
        nav.get_style_context().add_class("navbar")
        self.nav_btns = {}
        for tab, icon, tip in (("home", "home", "Logs"), ("templates", "squares", "Templates"),
                               ("profile", "person", "Profile")):
            b = ui.IconButton(icon, tip, 22, "sub")
            b.set_margin_top(6)
            b.set_margin_bottom(6)
            b.connect("clicked", lambda *_, t=tab: self.go_tab(t))
            self.nav_btns[tab] = b
            nav.add(b)
        vbox.pack_end(nav, False, False, 0)
        outer.add(vbox)

        self.toast = Gtk.Revealer()
        self.toast.set_halign(Gtk.Align.CENTER)
        self.toast.set_valign(Gtk.Align.END)
        self.toast.set_margin_bottom(70)
        self.toast_label = ui.label("")
        tb = Gtk.Box()
        tb.get_style_context().add_class("header")
        ui.pad(tb, 10)
        tb.add(self.toast_label)
        self.toast.add(tb)
        outer.add_overlay(self.toast)
        self.add(outer)

        for cls in (HomePage, TemplatesPage, ProfilePage):
            self.add_page(cls(self))
        self.go_tab("home")
        self.connect("key-press-event", self._key)
        self._listener = lambda what: self.refresh(what)
        self.store.connect(self._listener)
        self.connect("destroy", lambda *_: self.store.disconnect(self._listener))

    def add_page(self, page):
        old = self.pages.get(page.name)
        if old is not None:
            self.stack.remove(old)
        self.pages[page.name] = page
        self.stack.add_named(page, page.name)
        page.show_all()
        return page

    def show(self, page):
        self.add_page(page)
        self.stack.set_visible_child(page)
        self._mark_nav(None)
        self.current = page

    def go_tab(self, tab):
        page = self.pages[tab]
        if tab == "home":
            page.build()
        self.stack.set_visible_child(page)
        self.current = page
        self._mark_nav(tab)

    def _mark_nav(self, tab):
        for t, b in self.nav_btns.items():
            b.color_key = "text" if t == tab else "sub"
            b.area.queue_draw()

    def refresh(self, what):
        for page in list(self.pages.values()):
            page.refresh(what)
        self.queue_draw()

    def set_theme(self, theme):
        self.theme = theme
        self.queue_draw()
        for page in self.pages.values():
            if isinstance(page, (StatsPage, LogPage, HomePage)):
                page.refresh("all")

    def show_toast(self, message):
        self.toast_label.set_text(message)
        self.toast.set_reveal_child(True)
        GLib.timeout_add(2600, lambda: self.toast.set_reveal_child(False))

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape and getattr(self, "current", None) not in \
                (self.pages.get("home"), self.pages.get("templates"), self.pages.get("profile")):
            page = self.current
            if isinstance(page, (StatsPage, GoalsPage, NotesPage)):
                self.open_log(page.log_id)
            else:
                self.go_tab("home")
            return True
        if isinstance(getattr(self, "current", None), LogPage):
            return self.current._key(_w, ev)
        return False

    # ---------- navigation ----------
    def open_log(self, log_id, day=None):
        if self.store.log(log_id) is None:
            return
        page = LogPage(self, log_id)
        self.show(page)
        if day:
            page.open_day(day)

    def open_stats(self, log_id):
        self.show(StatsPage(self, log_id))

    def open_goals(self, log_id):
        self.show(GoalsPage(self, log_id))

    def open_notes(self, log_id):
        self.show(NotesPage(self, log_id))

    def open_recap(self, year):
        self.show(RecapPage(self, year))

    def delete_log(self, log_id):
        log = self.store.log(log_id)
        if ui.confirm(self, "Delete log?", f"“{log['title']}” and all of its {len(log['days'])} days will be "
                                           "deleted. This cannot be undone."):
            self.store.delete_log(log_id)
            self.go_tab("home")

    def export(self, log_id, fmt):
        log = self.store.log(log_id)
        name = safe_name(f"{log['title']}_{log['year']}") + "." + fmt
        path = ui.save_file_dialog(self, f"Export to {fmt.upper()}", name, [f"*.{fmt}"])
        if not path:
            return
        {"xlsx": export.save_xlsx, "csv": export.save_csv}.get(fmt, lambda p, l: export.save_pdf(
            p, l, self.store.settings["week_start"]))(path, log)
        self.show_toast(f"Exported {os.path.basename(path)}")

    def goal_dialog(self, log_id, goal=None):
        log = self.store.log(log_id)
        d = ui.themed_dialog(self, "Edit goal" if goal else "New goal")
        box = d.get_content_area()
        box.add(ui.label("Goal", ("sub",)))
        row = Gtk.Box(spacing=6)
        emoji = Gtk.Entry()
        emoji.set_width_chars(3)
        emoji.set_text(goal.get("emoji", "💯") if goal else "💯")
        row.pack_start(emoji, False, False, 0)
        title = Gtk.Entry()
        title.set_placeholder_text("e.g. Gym 100 times")
        title.set_text(goal["title"] if goal else "")
        row.pack_start(title, True, True, 0)
        box.add(row)
        row = Gtk.Box(spacing=8)
        target = Gtk.SpinButton.new_with_range(1, 366, 1)
        target.set_value(goal["target"] if goal else 100)
        row.add(ui.label("Days:"))
        row.add(target)
        period = Gtk.ComboBoxText()
        for k, v in (("week", "per week"), ("month", "per month"), ("year", "per year")):
            period.append(k, v)
        period.set_active_id(goal["period"] if goal else "year")
        row.add(period)
        box.add(row)
        box.add(ui.label("Count days with any of these keys", ("sub",)))
        checks = {}
        for k in log["keys"]:
            cb = Gtk.CheckButton()
            kb = Gtk.Box(spacing=6)
            kb.add(ui.swatch(k["color"], 14))
            kb.add(ui.label(k["name"]))
            cb.add(kb)
            cb.set_active(k["id"] in (goal["key_ids"] if goal else []) or (not goal and len(log["keys"]) == 1))
            checks[k["id"]] = cb
            box.add(cb)
        d.add_button("Cancel", Gtk.ResponseType.CANCEL)
        d.add_button("Save", Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
        d.show_all()
        if d.run() == Gtk.ResponseType.OK:
            keys = [k for k, cb in checks.items() if cb.get_active()]
            t = title.get_text().strip() or f"{int(target.get_value())} days"
            fields = dict(title=t, target=int(target.get_value()), period=period.get_active_id(),
                          key_ids=keys, emoji=emoji.get_text().strip() or "🎯")
            if goal:
                self.store.update_goal(log_id, goal["id"], **fields)
            else:
                self.store.add_goal(log_id, fields["title"], fields["target"], fields["period"],
                                    fields["key_ids"], fields["emoji"])
        d.destroy()
