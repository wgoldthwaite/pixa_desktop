"""Editor for one day (or several selected days): keys, note and photo."""

import os

from gi.repository import GdkPixbuf, Gdk, Gtk

from . import ui
from .store import MAX_KEYS_PER_DAY, today


class DayEditor(Gtk.Box):
    def __init__(self, store, log, days, compact=False, on_done=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.store, self.log_id, self.days = store, log["id"], sorted(days)
        self.on_done = on_done
        self.set_border_width(14)
        self.set_size_request(280, -1)
        multi = len(self.days) > 1
        log = self.log

        if multi:
            head = f"Fill {len(self.days)} days"
        else:
            d = self.days[0]
            head = d.strftime("%A %-d %B") + ("  ·  today" if d == today() else "")
        top = Gtk.Box(spacing=6)
        top.pack_start(ui.label(head, ("h2",)), True, True, 0)
        close = ui.IconButton("close", "Close", 14, "sub")
        close.connect("clicked", lambda *_: self.done())
        top.pack_end(close, False, False, 0)
        self.add(top)

        if not log["keys"]:
            self.add(ui.label("This log has no keys yet. Use + beside the grid to create one.", ("sub",), wrap=True))
        current = [] if multi else store.day_keys(log, self.days[0])
        self.selected = list(current)
        self.chips = {}
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(3 if compact else 2)
        # A fixed column count keeps GTK from sizing the window for a one-column layout.
        flow.set_min_children_per_line(min(len(log["keys"]), 3 if compact else 2) or 1)
        flow.set_row_spacing(6)
        flow.set_column_spacing(6)
        flow.set_homogeneous(True)
        for k in log["keys"]:
            chip = Gtk.ToggleButton()
            chip.get_style_context().add_class("keychip")
            box = Gtk.Box(spacing=8)
            box.pack_start(ui.swatch(k["color"], 18), False, False, 0)
            lab = ui.label(k["name"])
            lab.set_ellipsize(3)
            box.pack_start(lab, True, True, 0)
            chip.add(box)
            chip.set_active(k["id"] in current)
            chip.connect("toggled", self._toggled, k["id"])
            self.chips[k["id"]] = chip
            flow.add(chip)
        self.add(flow)
        self.limit = ui.label(f"Up to {MAX_KEYS_PER_DAY} keys per day — they share the pixel.", ("sub", "small"))
        self.add(self.limit)

        self.note = None
        if not multi:
            entry = store.entry(log, self.days[0]) or {}
            self.add(ui.label("Note", ("sub",)))
            self.note = Gtk.TextView()
            self.note.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.note.get_buffer().set_text(entry.get("note", ""))
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sw.set_size_request(-1, 64 if compact else 80)
            sw.add(self.note)
            self.add(sw)
            if not compact:
                self.photo_row = Gtk.Box(spacing=8)
                self.add(self.photo_row)
                self._build_photo(entry.get("photo"))

        actions = Gtk.Box(spacing=8)
        clear = ui.button("Clear" if not multi else "Clear days", ("flat", "danger"), self._clear)
        actions.pack_start(clear, False, False, 0)
        done = ui.button("Done", ("primary",), self.done)
        actions.pack_end(done, False, False, 0)
        self.add(actions)

    @property
    def log(self):
        return self.store.log(self.log_id)

    def _build_photo(self, photo):
        for c in self.photo_row.get_children():
            self.photo_row.remove(c)
        if photo and os.path.exists(self.store.photo_path(photo)):
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(self.store.photo_path(photo), 120, 80, True)
                img = Gtk.Image.new_from_pixbuf(pb)
                ev = Gtk.EventBox()
                ev.add(img)
                ev.connect("button-press-event", lambda *_: Gtk.show_uri_on_window(
                    None, "file://" + self.store.photo_path(photo), Gdk.CURRENT_TIME))
                ev.set_tooltip_text("Open photo")
                self.photo_row.pack_start(ev, False, False, 0)
            except Exception:  # unreadable image: still offer to remove it
                self.photo_row.pack_start(ui.label("Photo unavailable", ("sub",)), False, False, 0)
            self.photo_row.pack_start(ui.button("Remove photo", ("flat",), self._remove_photo), False, False, 0)
        else:
            self.photo_row.pack_start(ui.button("＋ Add photo", ("pill",), self._add_photo), False, False, 0)
        self.photo_row.show_all()

    def _add_photo(self):
        path = ui.open_file_dialog(self.get_toplevel(), "Choose a photo", [], mime_images=True)
        if path:
            name = self.store.import_photo(path)
            self.store.set_days(self.log_id, self.days, photo=name)
            self._build_photo(name)

    def _remove_photo(self):
        self.store.set_days(self.log_id, self.days, photo="")
        self._build_photo(None)

    def _toggled(self, chip, key_id):
        if chip.get_active():
            if key_id not in self.selected:
                if len(self.selected) >= MAX_KEYS_PER_DAY:
                    # Keep the four-key rule: drop the oldest choice.
                    dropped = self.selected.pop(0)
                    self.chips[dropped].handler_block_by_func(self._toggled)
                    self.chips[dropped].set_active(False)
                    self.chips[dropped].handler_unblock_by_func(self._toggled)
                self.selected.append(key_id)
        elif key_id in self.selected:
            self.selected.remove(key_id)
        self.store.set_days(self.log_id, self.days, keys=self.selected, mode="set")

    def _clear(self):
        self.store.set_days(self.log_id, self.days, keys=[], note="", photo="")
        if self.note:
            self.note.get_buffer().set_text("")
        self.done()

    def commit_note(self):
        if self.note is None or self.log is None:
            return
        buf = self.note.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        old = (self.store.entry(self.log, self.days[0]) or {}).get("note", "")
        if text.strip() != old:
            self.store.set_days(self.log_id, self.days, note=text)

    def done(self):
        self.commit_note()
        if self.on_done:
            cb, self.on_done = self.on_done, None
            cb()


def popover_editor(store, log, days, relative_to, rect, on_closed=None):
    """Day editor as a popover anchored on a drawing-area rect (app window)."""
    pop = Gtk.Popover()
    pop.set_relative_to(relative_to)
    r = Gdk.Rectangle()
    r.x, r.y, r.width, r.height = [int(v) for v in rect]
    pop.set_pointing_to(r)
    pop.set_position(Gtk.PositionType.RIGHT)

    def closed(*_):
        editor.commit_note()
        if on_closed:
            on_closed()

    editor = DayEditor(store, log, days, on_done=lambda: pop.popdown())
    pop.add(editor)
    pop.connect("closed", closed)
    editor.show_all()
    pop.popup()
    return pop


class PopupEditor(Gtk.Window):
    """Day editor as a small undecorated window, used by desktop widgets whose own
    window is too small to host a popover."""

    def __init__(self, store, log, days, parent, x, y, theme, on_closed=None):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.theme = theme
        self.on_closed = on_closed
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_transient_for(parent)
        self.set_keep_above(True)
        self.set_wmclass("pixa-desktop-popup", "pixa-desktop-popup")
        ui.root_style(self)
        frame = Gtk.Box()
        frame.get_style_context().add_class("card")
        self.editor = DayEditor(store, log, days, compact=True, on_done=self.close)
        frame.add(self.editor)
        self.add(frame)
        self.connect("focus-out-event", self._focus_out)
        self.connect("key-press-event", self._key)
        self.connect("destroy", self._destroyed)
        self.show_all()
        w, h = self.get_size()
        screen = parent.get_screen()
        mon = screen.get_display().get_monitor_at_point(int(x), int(y)).get_geometry()
        x = min(max(mon.x + 8, x), mon.x + mon.width - w - 8)
        y = min(max(mon.y + 8, y), mon.y + mon.height - h - 8)
        self.move(int(x), int(y))
        self._armed = False
        # Ignore the focus churn that happens while the window maps.
        from gi.repository import GLib
        GLib.timeout_add(400, self._arm)

    def _arm(self):
        self._armed = True
        return False

    def _focus_out(self, *_):
        # Child dialogs (file chooser) also steal focus; only close when nothing of ours is focused.
        if self._armed and not any(w.is_active() for w in Gtk.Window.list_toplevels() if w.get_transient_for() is self):
            self.close()
        return False

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def close(self):
        if self.get_realized():
            self.editor.commit_note()
            self.destroy()

    def _destroyed(self, *_):
        if self.on_closed:
            self.on_closed()
