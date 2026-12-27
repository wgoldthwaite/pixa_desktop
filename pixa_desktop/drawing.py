"""Cairo rendering shared by the app window, the desktop widgets and the exporters."""

import calendar
import datetime as dt
import math

import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

from .stats import MONTH_LETTERS, MONTH_NAMES, weekday_labels  # noqa: E402
from .store import iso  # noqa: E402

# Pastel swatches sampled from Pixa's own logs, ordered so neighbours look good together.
PALETTE = [
    "#7DB87F", "#C5E8C7", "#A8D5A2", "#FFF6A8", "#FFE08A", "#FFC48C",
    "#FA9C8A", "#F5525E", "#FF6F91", "#FA9BE6", "#FCD9F4", "#F7C6D9",
    "#B48CC8", "#D7C9F4", "#C8B6FF", "#8FBCD4", "#C3DDF7", "#9AD0EC",
    "#6FA8DC", "#80CBC4", "#B5EAD7", "#D4B896", "#BDBDBD", "#6E6E73",
]

THEMES = {
    "light": {
        "bg": "#F4F4F6", "card": "#FFFFFF", "text": "#1C1C1E", "sub": "#8E8E93",
        "empty": "#E8E8EB", "future": "#F0F0F2", "outline": "#3A3A3C", "line": "#E5E5EA",
        "accent": "#7DB87F", "shadow": (0, 0, 0, 0.10), "select": "#4A90E2",
    },
    "dark": {
        "bg": "#111113", "card": "#1D1D20", "text": "#F2F2F7", "sub": "#9A9AA0",
        "empty": "#323236", "future": "#28282B", "outline": "#F2F2F7", "line": "#38383C",
        "accent": "#7DB87F", "shadow": (0, 0, 0, 0.45), "select": "#6CA8F0",
    },
}


def rgb(hexcolor):
    h = hexcolor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def set_color(cr, color, alpha=1.0):
    if isinstance(color, tuple):
        if len(color) == 4:
            cr.set_source_rgba(*color)
        else:
            cr.set_source_rgba(*color, alpha)
    else:
        cr.set_source_rgba(*rgb(color), alpha)


def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def text(cr, s, x, y, size, color, weight="normal", align="left", valign="baseline", family="Sans"):
    """Draw text with Pango (so emoji and every script render); returns its width.
    valign 'middle' centres the line on y, 'baseline' puts the baseline on y."""
    layout = PangoCairo.create_layout(cr)
    desc = Pango.FontDescription.from_string(family)
    desc.set_absolute_size(size * Pango.SCALE)
    if weight == "bold":
        desc.set_weight(Pango.Weight.BOLD)
    layout.set_font_description(desc)
    layout.set_text(s, -1)
    _ink, logical = layout.get_pixel_extents()
    w = logical.width
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    if valign == "middle":
        y -= logical.height / 2
    else:
        y -= layout.get_baseline() / Pango.SCALE
    set_color(cr, color)
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, layout)
    return w


def text_width(cr, s, size, weight="normal", family="Sans"):
    layout = PangoCairo.create_layout(cr)
    desc = Pango.FontDescription.from_string(family)
    desc.set_absolute_size(size * Pango.SCALE)
    if weight == "bold":
        desc.set_weight(Pango.Weight.BOLD)
    layout.set_font_description(desc)
    layout.set_text(s, -1)
    return layout.get_pixel_extents()[1].width


def draw_pixel(cr, x, y, w, h, colors, empty, radius=None, outline=None, outline_w=1.6):
    """One day. Several keys split the pixel into vertical stripes, like Pixa."""
    r = radius if radius is not None else min(w, h) * 0.24
    cr.save()
    rounded_rect(cr, x, y, w, h, r)
    if not colors:
        set_color(cr, empty)
        cr.fill()
    else:
        cr.clip()
        n = len(colors)
        for i, c in enumerate(colors):
            set_color(cr, c)
            cr.rectangle(x + w * i / n, y, w / n + 0.6, h)
            cr.fill()
    cr.restore()
    if outline:
        cr.save()
        inset = outline_w / 2
        rounded_rect(cr, x + inset, y + inset, w - outline_w, h - outline_w, max(r - inset, 1))
        set_color(cr, outline)
        cr.set_line_width(outline_w)
        cr.stroke()
        cr.restore()


def day_colors(log, day, highlight=None):
    entry = log["days"].get(iso(day))
    if not entry:
        return []
    by_id = {k["id"]: k["color"] for k in log["keys"]}
    ids = [k for k in entry.get("keys", []) if k in by_id]
    if highlight:
        return [by_id[highlight]] if highlight in ids else []
    return [by_id[k] for k in ids]


def valid_day(year, month, day):
    return day <= calendar.monthrange(year, month)[1]


class GridLayout:
    """Months across, day-of-month down. The year view is months 1-12 x days 1-31;
    widgets use a window of recent months and days."""

    def __init__(self, year, months, days, x, y, width, height, label_scale=1.0, max_cell=None,
                 show_labels=True, square=True, max_aspect=1.9):
        self.year, self.months, self.days = year, list(months), list(days)
        self.show_labels = show_labels
        cols, rows = len(self.months), len(self.days)
        # Solve for the cell size that fits both directions, with labels scaled to the cell.
        gap_ratio = 0.22
        label_w_ratio = 1.15 * label_scale if show_labels else 0
        label_h_ratio = 1.0 * label_scale if show_labels else 0
        by_w = width / (label_w_ratio + cols + (cols - 1) * gap_ratio)
        by_h = height / (label_h_ratio + rows + (rows - 1) * gap_ratio)
        cell = min(by_w, by_h)
        if max_cell:
            cell = min(cell, max_cell)
        self.cell = self.ch = cell
        self.gap = cell * gap_ratio
        self.label_w = cell * label_w_ratio
        self.label_h = cell * label_h_ratio
        self.cw = cell
        if not square:
            # Widgets stretch pixels sideways to fill the card, like Pixa's home-screen widgets.
            self.cw = min(cell * max_aspect, (width - self.label_w - (cols - 1) * self.gap) / cols)
        grid_w = self.label_w + cols * self.cw + (cols - 1) * self.gap
        grid_h = self.label_h + rows * cell + (rows - 1) * self.gap
        self.width, self.height = grid_w, grid_h
        self.x0 = x
        self.y0 = y
        self.font = max(7.0, cell * 0.62)

    def cell_rect(self, col, row):
        return (self.x0 + self.label_w + col * (self.cw + self.gap),
                self.y0 + self.label_h + row * (self.ch + self.gap), self.cw, self.ch)

    def date_at(self, px, py):
        col = (px - self.x0 - self.label_w) / (self.cw + self.gap)
        row = (py - self.y0 - self.label_h) / (self.ch + self.gap)
        if col < 0 or row < 0:
            return None
        c, r = int(col), int(row)
        if c >= len(self.months) or r >= len(self.days):
            return None
        # Ignore clicks that land in the gap between pixels.
        if col - c > self.cw / (self.cw + self.gap) + 0.05 or row - r > self.ch / (self.ch + self.gap) + 0.05:
            return None
        m, d = self.months[c], self.days[r]
        year = self.year
        if isinstance(m, tuple):
            year, m = m
        if not valid_day(year, m, d):
            return None
        return dt.date(year, m, d)

    def draw(self, cr, log, theme, today, highlight=None, selection=(), hover=None, dim_future=False):
        t = THEMES[theme] if isinstance(theme, str) else theme
        if self.show_labels:
            for c, m in enumerate(self.months):
                month = m[1] if isinstance(m, tuple) else m
                x, y, w, h = self.cell_rect(c, 0)
                text(cr, MONTH_LETTERS[month - 1], x + w / 2, self.y0 + self.label_h * 0.45,
                     self.font, t["text"], align="center", valign="middle")
            for r, d in enumerate(self.days):
                x, y, w, h = self.cell_rect(0, r)
                text(cr, str(d), self.x0 + self.label_w * 0.42, y + h / 2, self.font * 0.92,
                     t["text"], align="center", valign="middle")
        for c, m in enumerate(self.months):
            year = self.year
            if isinstance(m, tuple):
                year, m = m
            for r, d in enumerate(self.days):
                if not valid_day(year, m, d):
                    continue
                day = dt.date(year, m, d)
                x, y, w, h = self.cell_rect(c, r)
                colors = day_colors(log, day, highlight) if log else []
                empty = t["future"] if (dim_future and day > today) else t["empty"]
                outline = None
                if day in selection:
                    outline = t["select"]
                elif day == today:
                    outline = t["outline"]
                elif hover == day:
                    outline = t["sub"]
                draw_pixel(cr, x, y, w, h, colors, empty, outline=outline,
                           outline_w=max(1.2, self.cell * 0.09))


class CalendarLayout:
    """Stacked month calendars (Pixa's 'monthly view')."""

    def __init__(self, year, months, week_start, x, y, width, max_cell=44):
        self.year, self.months, self.week_start = year, list(months), week_start
        self.x0, self.y0 = x, y
        self.cell = min(max_cell, (width - 6 * 6) / 7)
        self.gap = self.cell * 0.16
        self.width = 7 * self.cell + 6 * self.gap
        self.title_h = self.cell * 0.95
        self.head_h = self.cell * 0.7
        self.blocks = []  # (month, top y, rows)
        cy = y + self.head_h
        for m in self.months:
            first = dt.date(year, m, 1)
            offset = (first.weekday() - week_start) % 7
            rows = math.ceil((offset + calendar.monthrange(year, m)[1]) / 7)
            self.blocks.append((m, cy, rows, offset))
            cy += self.title_h + rows * (self.cell + self.gap) + self.cell * 0.4
        self.height = cy - y

    def cell_rect(self, block, index):
        m, top, rows, offset = block
        pos = offset + index
        col, row = pos % 7, pos // 7
        return (self.x0 + col * (self.cell + self.gap),
                top + self.title_h + row * (self.cell + self.gap), self.cell, self.cell)

    def date_at(self, px, py):
        for block in self.blocks:
            m = block[0]
            for i in range(calendar.monthrange(self.year, m)[1]):
                x, y, w, h = self.cell_rect(block, i)
                if x <= px <= x + w and y <= py <= y + h:
                    return dt.date(self.year, m, i + 1)
        return None

    def month_top(self, month):
        for m, top, rows, offset in self.blocks:
            if m == month:
                return top
        return self.y0

    def draw(self, cr, log, theme, today, highlight=None, selection=(), hover=None):
        t = THEMES[theme] if isinstance(theme, str) else theme
        for i, label in enumerate(weekday_labels(self.week_start)):
            text(cr, label[0], self.x0 + i * (self.cell + self.gap) + self.cell / 2, self.y0 + self.head_h / 2,
                 self.cell * 0.3, t["sub"], align="center", valign="middle")
        for block in self.blocks:
            m, top = block[0], block[1]
            text(cr, f"{MONTH_NAMES[m - 1]} {self.year}", self.x0, top + self.title_h * 0.55,
                 self.cell * 0.34, t["text"], valign="middle")
            for i in range(calendar.monthrange(self.year, m)[1]):
                day = dt.date(self.year, m, i + 1)
                x, y, w, h = self.cell_rect(block, i)
                colors = day_colors(log, day, highlight)
                outline = t["select"] if day in selection else (t["outline"] if day == today else
                                                                (t["sub"] if hover == day else None))
                draw_pixel(cr, x, y, w, h, colors, t["empty"] if colors else t["card"], outline=outline,
                           outline_w=max(1.2, self.cell * 0.05))
                if not colors and outline is None:
                    pass
                text(cr, str(i + 1), x + w / 2, y + h / 2, self.cell * 0.3,
                     "#1C1C1E" if colors else t["sub"], align="center", valign="middle")


# ---------------------------------------------------------------- charts

def _nice_max(v):
    if v <= 0:
        return 4
    mag = 10 ** math.floor(math.log10(v))
    for step in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if step * mag >= v:
            return step * mag
    return 10 * mag


def _axes(cr, x, y, w, h, vmax, t, ticks=4, fmt="{:g}"):
    for i in range(ticks + 1):
        yy = y + h - h * i / ticks
        cr.save()
        set_color(cr, t["line"])
        cr.set_line_width(1)
        cr.set_dash([3, 3] if i else [])
        cr.move_to(x, round(yy) + 0.5)
        cr.line_to(x + w, round(yy) + 0.5)
        cr.stroke()
        cr.restore()
        text(cr, fmt.format(round(vmax * i / ticks, 1)), x - 6, yy, 10, t["sub"], align="right", valign="middle")


def line_chart(cr, x, y, w, h, series, labels, theme, percent=False):
    """series: [(color, [values...])]"""
    t = THEMES[theme] if isinstance(theme, str) else theme
    left, bottom = 34, 20
    px, py, pw, ph = x + left, y + 6, w - left - 6, h - bottom - 8
    vmax = 100 if percent else _nice_max(max((max(v) for _, v in series if v), default=0))
    _axes(cr, px, py, pw, ph, vmax, t, fmt="{:g}%" if percent else "{:g}")
    n = len(labels)
    step = pw / max(1, n - 1)
    for i, lab in enumerate(labels):
        text(cr, lab, px + i * step, py + ph + 14, 9.5, t["sub"], align="center")
    for color, values in series:
        pts = [(px + i * step, py + ph - ph * (v / vmax if vmax else 0)) for i, v in enumerate(values)]
        if not pts:
            continue
        set_color(cr, color)
        cr.set_line_width(2)
        cr.set_line_join(1)
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        cr.stroke()
        for p in pts:
            cr.arc(p[0], p[1], 2.8, 0, 2 * math.pi)
            cr.fill()


def bar_chart(cr, x, y, w, h, bars, theme):
    """bars: [(label, value, color)]"""
    t = THEMES[theme] if isinstance(theme, str) else theme
    left, bottom = 34, 22
    px, py, pw, ph = x + left, y + 14, w - left - 6, h - bottom - 16
    vmax = _nice_max(max((b[1] for b in bars), default=0))
    _axes(cr, px, py, pw, ph, vmax, t)
    if not bars:
        return
    slot = pw / len(bars)
    bw = min(46, slot * 0.55)
    for i, (label, value, color) in enumerate(bars):
        cx = px + slot * (i + 0.5)
        bh = ph * value / vmax if vmax else 0
        if bh > 0:
            # Round only the top corners: clip off the bottom of a taller rounded bar.
            cr.save()
            cr.rectangle(px, py - 20, pw, ph + 20)
            cr.clip()
            rounded_rect(cr, cx - bw / 2, py + ph - bh, bw, bh + 8, min(5, bw / 3))
            set_color(cr, color)
            cr.fill()
            cr.restore()
        text(cr, str(value), cx, py + ph - bh - 5, 10, t["text"], align="center")
        lab = label if len(label) <= 14 else label[:13] + "…"
        text(cr, lab, cx, py + ph + 15, 9.5, t["sub"], align="center")


def stacked_bars(cr, x, y, w, h, labels, series, theme):
    """series: [(color, [values per label])]"""
    t = THEMES[theme] if isinstance(theme, str) else theme
    left, bottom = 34, 20
    px, py, pw, ph = x + left, y + 8, w - left - 6, h - bottom - 10
    totals = [sum(s[1][i] for s in series) for i in range(len(labels))]
    vmax = _nice_max(max(totals, default=0))
    _axes(cr, px, py, pw, ph, vmax, t)
    slot = pw / max(1, len(labels))
    bw = min(30, slot * 0.5)
    for i, lab in enumerate(labels):
        cx = px + slot * (i + 0.5)
        base = py + ph
        for color, values in series:
            v = values[i]
            if not v:
                continue
            bh = ph * v / vmax
            set_color(cr, color)
            cr.rectangle(cx - bw / 2, base - bh, bw, bh)
            cr.fill()
            base -= bh
        text(cr, lab, cx, py + ph + 14, 9.5, t["sub"], align="center")


def donut(cr, cx, cy, radius, slices, theme, labels=True):
    """slices: [(value, color)] — percentages are written beside each slice like Pixa."""
    t = THEMES[theme] if isinstance(theme, str) else theme
    total = sum(v for v, _ in slices)
    inner = radius * 0.42
    if not total:
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.arc_negative(cx, cy, inner, 2 * math.pi, 0)
        set_color(cr, t["empty"])
        cr.fill()
        return
    a = -math.pi / 2
    for v, color in slices:
        if not v:
            continue
        span = 2 * math.pi * v / total
        cr.move_to(cx + inner * math.cos(a), cy + inner * math.sin(a))
        cr.arc(cx, cy, radius, a, a + span)
        cr.arc_negative(cx, cy, inner, a + span, a)
        cr.close_path()
        set_color(cr, color)
        cr.fill()
        if labels:
            mid = a + span / 2
            ox, oy = cx + (radius + 6) * math.cos(mid), cy + (radius + 6) * math.sin(mid)
            lx, ly = cx + (radius + 22) * math.cos(mid), cy + (radius + 22) * math.sin(mid)
            set_color(cr, t["sub"])
            cr.set_line_width(1)
            cr.move_to(ox, oy)
            cr.line_to(lx, ly)
            cr.stroke()
            pct = f"{100.0 * v / total:.1f}%"
            text(cr, pct, lx + (4 if math.cos(mid) >= 0 else -4), ly, 10, t["text"],
                 align="left" if math.cos(mid) >= 0 else "right", valign="middle")
        a += span
