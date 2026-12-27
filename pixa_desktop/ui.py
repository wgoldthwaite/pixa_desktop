"""GTK helpers: theming, drawn icons, and small reusable dialogs."""

import math

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .drawing import PALETTE, THEMES, rounded_rect, set_color  # noqa: E402


def resolve_theme(setting):
    if setting in ("light", "dark"):
        return setting
    # "system": honour the desktop's dark preference (Cinnamon and GNOME both expose one).
    for schema, key, dark in (("org.x.apps.portal", "color-scheme", "prefer-dark"),
                              ("org.gnome.desktop.interface", "color-scheme", "prefer-dark")):
        src = Gio.SettingsSchemaSource.get_default()
        if src and src.lookup(schema, True):
            s = Gio.Settings.new(schema)
            if key in s.list_keys() and s.get_string(key) == dark:
                return "dark"
    name = Gtk.Settings.get_default().get_property("gtk-theme-name") or ""
    return "dark" if "dark" in name.lower() else "light"


CSS = """
.pixa-root {{ background-color: {bg}; }}
.pixa-root, .pixa-root label {{ color: {text}; }}
.pixa-root .card {{ background-color: {card}; border-radius: 18px; }}
.pixa-root .sub {{ color: {sub}; }}
.pixa-root .title {{ font-size: 21px; font-weight: 600; }}
.pixa-root .h2 {{ font-size: 15px; font-weight: 600; }}
.pixa-root .big {{ font-size: 26px; font-weight: 700; }}
.pixa-root .small {{ font-size: 11px; }}
.pixa-root button.flat, .pixa-root button.icon {{
    background: none; border: none; box-shadow: none; padding: 4px 6px; min-height: 0; min-width: 0;
    color: {text}; border-radius: 10px; }}
.pixa-root button.flat:hover, .pixa-root button.icon:hover {{ background-color: alpha({text}, 0.07); }}
.pixa-root button.pill {{
    background: {bg}; border: none; box-shadow: none; border-radius: 999px; padding: 6px 14px; color: {text}; }}
.pixa-root button.pill:checked, .pixa-root button.pill.active {{ background: {text}; color: {card}; }}
.pixa-root button.pill:checked label, .pixa-root button.pill.active label {{ color: {card}; }}
.pixa-root button.primary {{
    background: {text}; color: {card}; border: none; box-shadow: none; border-radius: 14px; padding: 9px 18px; }}
.pixa-root button.primary label {{ color: {card}; font-weight: 600; }}
.pixa-root button.danger label {{ color: #E0464E; }}
.pixa-root button.cardbtn {{ background: {card}; border: none; box-shadow: none; border-radius: 18px; padding: 0; }}
.pixa-root button.cardbtn:hover {{ background: mix({card}, {text}, 0.03); }}
.pixa-root .header {{ background-color: {card}; border-radius: 14px; }}
.pixa-root .toolbar {{ background-color: {bg}; border-radius: 12px; padding: 0 4px; }}
.pixa-root .navbar {{ background-color: {card}; border-top: 1px solid {line}; }}
.pixa-root entry, .pixa-root textview, .pixa-root textview text {{
    background-color: {bg}; color: {text}; border: none; box-shadow: none; border-radius: 10px; }}
.pixa-root entry {{ padding: 8px 10px; }}
.pixa-root textview {{ padding: 8px; }}
.pixa-root separator {{ background-color: {line}; }}
.pixa-root scrolledwindow, .pixa-root viewport {{ background: transparent; border: none; }}
.pixa-root list, .pixa-root row {{ background: transparent; }}
.pixa-root popover, .pixa-root popover.background {{ background-color: {card}; border-radius: 16px; border: 1px solid {line}; }}
.pixa-root switch {{ border: none; }}
.pixa-root switch:checked {{ background-color: {accent}; }}
.pixa-root combobox button, .pixa-root spinbutton {{ background: {bg}; border: none; box-shadow: none; color: {text}; border-radius: 10px; }}
.pixa-root .keychip {{ border-radius: 12px; padding: 6px 10px; background: {bg}; border: 2px solid transparent; }}
.pixa-root .keychip:checked {{ border-color: {text}; }}
.pixa-root .pad-4 {{ padding: 4px; }}
.pixa-root .pad-6 {{ padding: 6px; }}
.pixa-root .pad-8 {{ padding: 8px; }}
.pixa-root .pad-10 {{ padding: 10px; }}
.pixa-root .pad-12 {{ padding: 12px; }}
.pixa-root .pad-14 {{ padding: 14px; }}
.pixa-root .pad-16 {{ padding: 16px; }}
.pixa-root .pad-24 {{ padding: 24px; }}
.pixa-root .pad-28 {{ padding: 28px; }}
.pixa-root .progress-track {{ background-color: {line}; border-radius: 999px; min-height: 8px; }}
"""

_provider = None


def apply_css(theme):
    global _provider
    t = THEMES[theme]
    css = CSS.format(**t)
    screen = Gdk.Screen.get_default()
    if _provider is not None:
        Gtk.StyleContext.remove_provider_for_screen(screen, _provider)
    _provider = Gtk.CssProvider()
    _provider.load_from_data(css.encode())
    Gtk.StyleContext.add_provider_for_screen(screen, _provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


# ---------------------------------------------------------------- icons

def draw_icon(cr, name, s, color):
    """Thin line icons in the spirit of Pixa's toolbar, drawn in a s x s box."""
    set_color(cr, color)
    cr.set_line_width(max(1.4, s / 14))
    cr.set_line_cap(1)
    cr.set_line_join(1)
    u = s / 24.0
    if name == "back":
        cr.move_to(15 * u, 5 * u); cr.line_to(8 * u, 12 * u); cr.line_to(15 * u, 19 * u); cr.stroke()
    elif name == "forward":
        cr.move_to(9 * u, 5 * u); cr.line_to(16 * u, 12 * u); cr.line_to(9 * u, 19 * u); cr.stroke()
    elif name == "undo":
        cr.move_to(7 * u, 6 * u); cr.line_to(4 * u, 9.5 * u); cr.line_to(7 * u, 13 * u); cr.stroke()
        cr.move_to(4.5 * u, 9.5 * u); cr.line_to(14 * u, 9.5 * u)
        cr.curve_to(22 * u, 9.5 * u, 22 * u, 19 * u, 14 * u, 19 * u); cr.line_to(9 * u, 19 * u); cr.stroke()
    elif name == "calendar":
        rounded_rect(cr, 4 * u, 5.5 * u, 16 * u, 14 * u, 2.5 * u); cr.stroke()
        cr.move_to(4 * u, 9.5 * u); cr.line_to(20 * u, 9.5 * u); cr.stroke()
        for i in range(3):
            for j in range(2):
                cr.rectangle((7 + i * 4) * u, (12 + j * 3.5) * u, 2 * u, 1.6 * u)
        cr.fill()
    elif name == "grid":
        for i in range(3):
            for j in range(3):
                rounded_rect(cr, (4.5 + i * 5.3) * u, (4.5 + j * 5.3) * u, 4 * u, 4 * u, 1 * u)
        cr.fill()
    elif name == "stats":
        for i, hgt in enumerate((7, 12, 9)):
            rounded_rect(cr, (5 + i * 5.5) * u, (19 - hgt) * u, 3.4 * u, hgt * u, 0.8 * u)
            cr.stroke()
    elif name == "more":
        for i in range(3):
            cr.arc((6 + i * 6) * u, 12 * u, 1.5 * u, 0, 2 * math.pi); cr.fill()
    elif name == "plus":
        cr.move_to(12 * u, 5 * u); cr.line_to(12 * u, 19 * u); cr.move_to(5 * u, 12 * u); cr.line_to(19 * u, 12 * u); cr.stroke()
    elif name == "close":
        cr.move_to(6 * u, 6 * u); cr.line_to(18 * u, 18 * u); cr.move_to(18 * u, 6 * u); cr.line_to(6 * u, 18 * u); cr.stroke()
    elif name == "home":
        cr.move_to(4 * u, 11 * u); cr.line_to(12 * u, 4 * u); cr.line_to(20 * u, 11 * u); cr.stroke()
        cr.move_to(6.5 * u, 10 * u); cr.line_to(6.5 * u, 20 * u); cr.line_to(17.5 * u, 20 * u); cr.line_to(17.5 * u, 10 * u); cr.stroke()
    elif name == "squares":
        for i in range(2):
            for j in range(2):
                rounded_rect(cr, (4 + i * 8.5) * u, (4 + j * 8.5) * u, 7.5 * u, 7.5 * u, 1.2 * u)
        cr.fill()
    elif name == "person":
        cr.arc(12 * u, 8.5 * u, 4 * u, 0, 2 * math.pi); cr.fill()
        cr.arc(12 * u, 22 * u, 8 * u, math.pi, 2 * math.pi); cr.fill()
    elif name == "share":
        cr.move_to(12 * u, 3.5 * u); cr.line_to(12 * u, 14 * u); cr.stroke()
        cr.move_to(8 * u, 7.5 * u); cr.line_to(12 * u, 3.5 * u); cr.line_to(16 * u, 7.5 * u); cr.stroke()
        cr.move_to(8.5 * u, 10 * u); cr.line_to(5.5 * u, 10 * u); cr.line_to(5.5 * u, 20 * u)
        cr.line_to(18.5 * u, 20 * u); cr.line_to(18.5 * u, 10 * u); cr.line_to(15.5 * u, 10 * u); cr.stroke()
    elif name == "pin":
        rounded_rect(cr, 3.5 * u, 5 * u, 17 * u, 14 * u, 3 * u); cr.stroke()
        rounded_rect(cr, 6.5 * u, 8 * u, 5 * u, 5 * u, 1 * u); cr.fill()


class IconButton(Gtk.Button):
    def __init__(self, icon, tooltip=None, size=20, color_key="text"):
        super().__init__()
        self.icon, self.size, self.color_key = icon, size, color_key
        self.get_style_context().add_class("icon")
        self.set_relief(Gtk.ReliefStyle.NONE)
        if tooltip:
            self.set_tooltip_text(tooltip)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(size, size)
        self.area.connect("draw", self._draw)
        self.add(self.area)
        self.theme = "light"

    def set_icon(self, icon):
        self.icon = icon
        self.area.queue_draw()

    def _draw(self, area, cr):
        win = self.get_toplevel()
        theme = getattr(win, "theme", "light")
        color = THEMES[theme][self.color_key]
        if not self.get_sensitive():
            color = THEMES[theme]["line"]
        draw_icon(cr, self.icon, self.size, color)


def label(text, classes=(), xalign=0.0, wrap=False, markup=False):
    lab = Gtk.Label()
    if markup:
        lab.set_markup(text)
    else:
        lab.set_text(text)
    lab.set_xalign(xalign)
    if wrap:
        lab.set_line_wrap(True)
        lab.set_max_width_chars(40)
    for c in classes:
        lab.get_style_context().add_class(c)
    return lab


def button(text, classes=("flat",), callback=None):
    b = Gtk.Button(label=text)
    for c in classes:
        b.get_style_context().add_class(c)
    if callback:
        b.connect("clicked", lambda *_: callback())
    return b


def swatch(color, size=22, outline=None):
    area = Gtk.DrawingArea()
    area.set_size_request(size, size)

    def draw(_a, cr):
        rounded_rect(cr, 1, 1, size - 2, size - 2, size * 0.24)
        set_color(cr, area.color)
        cr.fill()
        if area.outline:
            rounded_rect(cr, 1, 1, size - 2, size - 2, size * 0.24)
            set_color(cr, area.outline)
            cr.set_line_width(2)
            cr.stroke()

    area.color, area.outline = color, outline
    area.connect("draw", draw)
    return area


def pad(widget, px):
    """CSS padding (GTK3's border_width sits outside the styled box, so backgrounds miss it)."""
    widget.get_style_context().add_class(f"pad-{px}")
    return widget


def root_style(widget):
    widget.get_style_context().add_class("pixa-root")


# ---------------------------------------------------------------- dialogs

def themed_dialog(parent, title):
    d = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    d.set_default_size(360, -1)
    root_style(d)
    area = d.get_content_area()
    area.set_border_width(16)
    area.set_spacing(12)
    d.theme = getattr(parent, "theme", "light")
    return d


def confirm(parent, title, message, ok="Delete", danger=True):
    d = themed_dialog(parent, title)
    d.get_content_area().add(label(message, wrap=True))
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    b = d.add_button(ok, Gtk.ResponseType.OK)
    if danger:
        b.get_style_context().add_class("destructive-action")
    d.show_all()
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


class ColorPicker(Gtk.Box):
    """Pixa-style swatch grid plus 'Custom…' (color wheel with hex entry)."""

    def __init__(self, color):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.color = color
        self.flow = Gtk.FlowBox()
        self.flow.set_max_children_per_line(8)
        self.flow.set_min_children_per_line(8)
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_row_spacing(6)
        self.flow.set_column_spacing(6)
        self.swatches = []
        for c in PALETTE:
            b = Gtk.Button()
            b.get_style_context().add_class("icon")
            sw = swatch(c, 26)
            b.add(sw)
            b.connect("clicked", lambda _b, c=c: self.set_color(c))
            self.swatches.append(sw)
            self.flow.add(b)
        self.pack_start(self.flow, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.preview = swatch(color, 26)
        row.pack_start(self.preview, False, False, 0)
        self.hex = Gtk.Entry()
        self.hex.set_text(color.upper())
        self.hex.set_width_chars(9)
        self.hex.connect("changed", self._hex_changed)
        row.pack_start(self.hex, False, False, 0)
        custom = button("Custom…", ("pill",), self._custom)
        row.pack_end(custom, False, False, 0)
        self.pack_start(row, False, False, 0)
        self._mark()

    def _mark(self):
        for sw in self.swatches:
            sw.outline = "#1C1C1E" if sw.color.lower() == self.color.lower() else None
            sw.queue_draw()
        self.preview.color = self.color
        self.preview.queue_draw()

    def set_color(self, c):
        self.color = c
        if self.hex.get_text().upper() != c.upper():
            self.hex.set_text(c.upper())
        self._mark()

    def _hex_changed(self, entry):
        t = entry.get_text().strip()
        if not t.startswith("#"):
            t = "#" + t
        if len(t) == 7:
            try:
                int(t[1:], 16)
            except ValueError:
                return
            self.color = t
            self._mark()

    def _custom(self):
        d = Gtk.ColorChooserDialog(title="Choose a color", transient_for=self.get_toplevel())
        rgba = Gdk.RGBA()
        rgba.parse(self.color)
        d.set_rgba(rgba)
        d.set_property("show-editor", True)
        if d.run() == Gtk.ResponseType.OK:
            c = d.get_rgba()
            self.set_color("#%02X%02X%02X" % (int(c.red * 255), int(c.green * 255), int(c.blue * 255)))
        d.destroy()


def key_dialog(parent, name="", color=None, title="New key"):
    """Returns (name, color) or None."""
    d = themed_dialog(parent, title)
    box = d.get_content_area()
    box.add(label("Name", ("sub",)))
    entry = Gtk.Entry()
    entry.set_text(name)
    entry.set_placeholder_text("e.g. 5 stars, read today, cardio")
    entry.set_activates_default(True)
    box.add(entry)
    box.add(label("Color", ("sub",)))
    picker = ColorPicker(color or PALETTE[len(name) % len(PALETTE)])
    box.add(picker)
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    ok = d.add_button("Save", Gtk.ResponseType.OK)
    ok.get_style_context().add_class("suggested-action")
    d.set_default_response(Gtk.ResponseType.OK)
    d.show_all()
    while True:
        r = d.run()
        if r != Gtk.ResponseType.OK:
            d.destroy()
            return None
        n = entry.get_text().strip()
        if n:
            d.destroy()
            return n, picker.color
        entry.grab_focus()


def text_dialog(parent, title, prompt, value="", emoji=True):
    d = themed_dialog(parent, title)
    box = d.get_content_area()
    box.add(label(prompt, ("sub",)))
    row = Gtk.Box(spacing=6)
    entry = Gtk.Entry()
    entry.set_text(value)
    entry.set_activates_default(True)
    row.pack_start(entry, True, True, 0)
    if emoji:
        eb = button("☺", ("pill",), lambda: entry.emit("insert-emoji"))
        eb.set_tooltip_text("Insert emoji (Ctrl+.)")
        row.pack_start(eb, False, False, 0)
    box.add(row)
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    ok = d.add_button("Save", Gtk.ResponseType.OK)
    ok.get_style_context().add_class("suggested-action")
    d.set_default_response(Gtk.ResponseType.OK)
    d.show_all()
    r = d.run()
    val = entry.get_text().strip()
    d.destroy()
    return val if r == Gtk.ResponseType.OK and val else None


def save_file_dialog(parent, title, name, patterns):
    d = Gtk.FileChooserDialog(title=title, transient_for=parent, action=Gtk.FileChooserAction.SAVE)
    d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
    d.set_do_overwrite_confirmation(True)
    d.set_current_name(name)
    pics = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS)
    if pics:
        d.set_current_folder(pics)
    f = Gtk.FileFilter()
    f.set_name(", ".join(patterns))
    for p in patterns:
        f.add_pattern(p)
    d.add_filter(f)
    path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
    d.destroy()
    return path


def open_file_dialog(parent, title, patterns, mime_images=False):
    d = Gtk.FileChooserDialog(title=title, transient_for=parent, action=Gtk.FileChooserAction.OPEN)
    d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
    f = Gtk.FileFilter()
    f.set_name(", ".join(patterns) if patterns else "Images")
    for p in patterns:
        f.add_pattern(p)
    if mime_images:
        f.add_pixbuf_formats()
    d.add_filter(f)
    path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
    d.destroy()
    return path


def toast(parent, message):
    """Brief message in a dialog-free way: a popover-like info bar on the window if available."""
    if hasattr(parent, "show_toast"):
        parent.show_toast(message)
