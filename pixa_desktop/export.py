"""Share images (PNG), PDF reports, Excel/CSV exports and JSON backups."""

import calendar
import csv
import datetime as dt
import json
import zipfile
from xml.sax.saxutils import escape

import cairo

from . import stats
from .drawing import (THEMES, CalendarLayout, GridLayout, bar_chart, line_chart,
                      rounded_rect, set_color, text, text_width)
from .store import iso, today


# ---------------------------------------------------------------- share images

def _legend(cr, log, x, y, w, t, size=13):
    """The keys column: name above a swatch, as in the app."""
    sw = size * 1.6
    for k in log["keys"]:
        text(cr, k["name"], x + w / 2, y + size, size, t["text"], align="center")
        rounded_rect(cr, x + w / 2 - sw / 2, y + size * 1.6, sw, sw, sw * 0.24)
        set_color(cr, k["color"])
        cr.fill()
        y += size * 1.6 + sw + size * 1.4
    return y


def render_share(cr, log, width, height, theme="light", mode="year", month=None, transparent=False,
                 week_start=0):
    t = THEMES[theme]
    if not transparent:
        set_color(cr, t["card"])
        cr.paint()
    pad = width * 0.06
    text(cr, log["title"], pad, pad + 26, 30, t["text"], weight="bold")
    sub = str(log["year"]) if mode == "year" else f"{stats.MONTH_NAMES[month - 1]} {log['year']}"
    text(cr, sub, pad, pad + 52, 16, t["sub"])
    top = pad + 76
    legend_w = width * 0.24
    if mode == "year":
        g = GridLayout(log["year"], range(1, 13), range(1, 32), pad, top,
                       width - 2 * pad - legend_w, height - top - pad)
        g.x0 = pad + max(0, (width - 2 * pad - legend_w - g.width) / 2)
        g.draw(cr, log, t, None)
        _legend(cr, log, g.x0 + g.width + 10, top + g.label_h, legend_w - 10, t, size=max(11, g.cell * 0.55))
    else:
        c = CalendarLayout(log["year"], [month], week_start, pad, top, width - 2 * pad - legend_w, max_cell=90)
        c.draw(cr, log, t, None)
        _legend(cr, log, pad + c.width + 14, top + c.head_h, legend_w - 14, t, size=max(11, c.cell * 0.22))


def share_size(mode):
    return (860, 1440) if mode == "year" else (1080, 1000)


def save_share_png(path, log, mode="year", month=None, transparent=False, theme="light", week_start=0):
    w, h = share_size(mode)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    render_share(cr, log, w, h, theme, mode, month or today().month, transparent, week_start)
    surface.write_to_png(path)


# ---------------------------------------------------------------- recap card

def render_recap(cr, rec, width, height, theme="light"):
    t = THEMES[theme]
    set_color(cr, t["card"])
    cr.paint()
    pad = 56
    text(cr, "Your year in pixels", pad, pad + 20, 20, t["sub"])
    text(cr, str(rec["year"]), pad, pad + 96, 84, t["text"], weight="bold")
    y = pad + 150
    tiles = [
        (f"{rec['pixels']}", "pixels colored"),
        (f"{rec['logs']}", "logs kept"),
        (f"{rec['notes']}", "notes written"),
    ]
    tw = (width - 2 * pad - 2 * 20) / 3
    for i, (big, small) in enumerate(tiles):
        x = pad + i * (tw + 20)
        rounded_rect(cr, x, y, tw, 120, 22)
        set_color(cr, t["bg"])
        cr.fill()
        text(cr, big, x + tw / 2, y + 62, 44, t["text"], weight="bold", align="center")
        text(cr, small, x + tw / 2, y + 96, 16, t["sub"], align="center")
    y += 170
    text(cr, "Most tracked", pad, y, 22, t["text"], weight="bold")
    y += 20
    top = rec["top_keys"] or []
    biggest = top[0][0] if top else 1
    for count, name, color, log_title in top:
        y += 46
        bw = (width - 2 * pad - 170) * count / biggest
        rounded_rect(cr, pad, y - 26, max(bw, 30), 34, 10)
        set_color(cr, color)
        cr.fill()
        text(cr, f"{name}", pad + 14, y - 4, 17, "#1C1C1E")
        text(cr, f"{count} days", width - pad, y - 4, 17, t["text"], align="right")
        text(cr, log_title, width - pad - 90, y - 4, 13, t["sub"], align="right")
    if not top:
        y += 40
        text(cr, "Nothing logged yet — start coloring!", pad, y, 17, t["sub"])
    y += 70
    facts = []
    if rec["longest"]:
        n, name, color, log_title = rec["longest"]
        facts.append(("🔥", f"Longest streak: {n} days of {name}", log_title, color))
    if rec["best_month"]:
        m, n = rec["best_month"]
        facts.append(("📅", f"Busiest month: {stats.MONTH_NAMES[m]}", f"{n} pixels", None))
    if rec["busiest_weekday"]:
        facts.append(("✨", f"You log most on {rec['busiest_weekday'][0]}s", f"{rec['busiest_weekday'][1]} pixels", None))
    if rec["most_consistent_log"]:
        pct, title = rec["most_consistent_log"]
        facts.append(("🎯", f"Most consistent: {title}", f"{pct:.0f}% of days filled", None))
    for emoji, line, sub, color in facts:
        rounded_rect(cr, pad, y - 30, width - 2 * pad, 76, 20)
        set_color(cr, t["bg"])
        cr.fill()
        text(cr, emoji, pad + 20, y + 16, 28, t["text"])
        text(cr, line, pad + 70, y + 2, 19, t["text"], weight="bold")
        text(cr, sub, pad + 70, y + 26, 14, t["sub"])
        y += 96
    # Mosaic of pixels per month as a sign-off.
    per = rec.get("per_month") or [0] * 12
    mx = max(per) or 1
    cell = (width - 2 * pad - 11 * 8) / 12
    by = height - pad - cell - 30
    for i in range(12):
        x = pad + i * (cell + 8)
        a = 0.15 + 0.85 * per[i] / mx
        rounded_rect(cr, x, by, cell, cell, cell * 0.24)
        set_color(cr, t["accent"], a)
        cr.fill()
        text(cr, stats.MONTH_LETTERS[i], x + cell / 2, by + cell + 22, 14, t["sub"], align="center")


def save_recap_png(path, rec, theme="light"):
    w, h = 1080, 1500
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    render_recap(cairo.Context(surface), rec, w, h, theme)
    surface.write_to_png(path)


# ---------------------------------------------------------------- PDF report

def save_pdf(path, log, week_start=0):
    w, h = 595, 842  # A4 in points
    surface = cairo.PDFSurface(path, w, h)
    cr = cairo.Context(surface)
    t = THEMES["light"]
    render_share(cr, log, w, h, "light", "year", transparent=True)
    cr.show_page()

    # Statistics page
    pad = 40
    start, end = stats.year_bounds(log["year"])
    text(cr, f"{log['title']} — statistics {log['year']}", pad, pad + 10, 18, t["text"], weight="bold")
    done, total = stats.completion(log, start, end)
    cur, longest, _ = stats.streaks(log)
    text(cr, f"Days logged: {done} of {total}   ·   Longest streak: {longest}   ·   Current streak: {cur}",
         pad, pad + 34, 11, t["sub"])
    c = stats.counts(log, start, end)
    bar_chart(cr, pad, pad + 50, w - 2 * pad, 220,
              [(k["name"], c[k["id"]], k["color"]) for k in log["keys"]], t)
    m = stats.monthly(log)
    text(cr, "Per month", pad, pad + 300, 13, t["text"], weight="bold")
    line_chart(cr, pad, pad + 310, w - 2 * pad, 200, [(k["color"], m[k["id"]]) for k in log["keys"]],
               stats.MONTH_ABBR, t)
    y = pad + 545
    text(cr, "Key", pad, y, 10, t["sub"])
    for i, head in enumerate(["Days", "Share", "Longest streak", "Best month"]):
        text(cr, head, pad + 200 + i * 80, y, 10, t["sub"])
    sh = stats.shares(c)
    for k in log["keys"]:
        y += 18
        rounded_rect(cr, pad, y - 9, 10, 10, 2.5)
        set_color(cr, k["color"])
        cr.fill()
        text(cr, k["name"], pad + 16, y, 10.5, t["text"])
        best, _ = stats.best_and_worst_month(log, k["id"])
        vals = [str(c[k["id"]]), f"{sh[k['id']]:.1f}%", str(stats.streaks(log, k["id"])[1]),
                stats.MONTH_NAMES[best] if best is not None else "—"]
        for i, v in enumerate(vals):
            text(cr, v, pad + 200 + i * 80, y, 10.5, t["text"])
    cr.show_page()

    # Notes
    notes = sorted((d, e["note"]) for d, e in log["days"].items() if e.get("note"))
    if notes:
        y = pad + 10
        text(cr, "Notes", pad, y, 18, t["text"], weight="bold")
        y += 26
        names = {k["id"]: k["name"] for k in log["keys"]}
        for d, note in notes:
            day = dt.date.fromisoformat(d)
            keys = ", ".join(names.get(k, "") for k in log["days"][d].get("keys", []))
            lines = _wrap(cr, note, w - 2 * pad - 10, 10.5)
            need = 18 + 14 * len(lines) + 8
            if y + need > h - pad:
                cr.show_page()
                y = pad + 10
            text(cr, f"{day.strftime('%a %d %b %Y')}" + (f"  ·  {keys}" if keys else ""), pad, y, 10, t["sub"])
            y += 16
            for line in lines:
                text(cr, line, pad + 10, y, 10.5, t["text"])
                y += 14
            y += 8
        cr.show_page()
    surface.finish()


def _wrap(cr, s, width, size):
    out = []
    for para in s.splitlines() or [""]:
        line = ""
        for word in para.split(" "):
            trial = (line + " " + word).strip()
            if text_width(cr, trial, size) > width and line:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return out


# ---------------------------------------------------------------- CSV / Excel

def _rows(log):
    names = {k["id"]: k["name"] for k in log["keys"]}
    start, end = stats.year_bounds(log["year"])
    for d in stats.daterange(start, end):
        e = log["days"].get(iso(d))
        if not e:
            continue
        yield d, [names[k] for k in e.get("keys", []) if k in names], e.get("note", "")


def save_csv(path, log):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "weekday", "keys", "note"])
        for d, keys, note in _rows(log):
            w.writerow([d.isoformat(), calendar.day_name[d.weekday()], "; ".join(keys), note])


def _col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref, value, style=0):
    st = f' s="{style}"' if style else ""
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{st}><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'


def _sheet(rows, widths=None):
    cols = ""
    if widths:
        cols = "<cols>" + "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>'
                                  for i, w in enumerate(widths)) + "</cols>"
    body = []
    for r, row in enumerate(rows):
        cells = "".join(_cell(f"{_col(c)}{r + 1}", v, s) for c, (v, s) in enumerate(row) if v is not None)
        body.append(f'<row r="{r + 1}">{cells}</row>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'{cols}<sheetData>{"".join(body)}</sheetData></worksheet>')


def save_xlsx(path, log):
    """A real .xlsx (no dependencies): a day list, a colored year grid and a summary."""
    keys = log["keys"]
    # style 0 default, 1 bold header, 2.. one fill per key
    fills = "".join(
        f'<fill><patternFill patternType="solid"><fgColor rgb="FF{k["color"].lstrip("#").upper()}"/>'
        f'<bgColor indexed="64"/></patternFill></fill>' for k in keys)
    xfs = ('<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
           '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" applyFont="1"/>' +
           "".join(f'<xf numFmtId="0" fontId="0" fillId="{i + 2}" borderId="0" applyFill="1"/>'
                   for i in range(len(keys))))
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
              '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
              f'<fills count="{len(keys) + 2}"><fill><patternFill patternType="none"/></fill>'
              f'<fill><patternFill patternType="gray125"/></fill>{fills}</fills>'
              '<borders count="1"><border/></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              f'<cellXfs count="{len(keys) + 2}">{xfs}</cellXfs></styleSheet>')
    style_of = {k["id"]: i + 2 for i, k in enumerate(keys)}
    names = {k["id"]: k["name"] for k in keys}

    days = [[("date", 1), ("weekday", 1), ("keys", 1), ("note", 1)]]
    for d, knames, note in _rows(log):
        days.append([(d.isoformat(), 0), (calendar.day_name[d.weekday()], 0), ("; ".join(knames), 0), (note, 0)])

    grid = [[("", 1)] + [(stats.MONTH_ABBR[m], 1) for m in range(12)]]
    for day in range(1, 32):
        row = [(day, 1)]
        for m in range(1, 13):
            if day > calendar.monthrange(log["year"], m)[1]:
                row.append((None, 0))
                continue
            e = log["days"].get(iso(dt.date(log["year"], m, day)))
            ids = [k for k in (e or {}).get("keys", []) if k in names]
            row.append((", ".join(names[k] for k in ids), style_of[ids[0]] if ids else 0))
        grid.append(row)

    c = stats.counts(log, *stats.year_bounds(log["year"]))
    sh = stats.shares(c)
    summary = [[("key", 1), ("days", 1), ("share %", 1), ("longest streak", 1)] +
               [(m, 1) for m in stats.MONTH_ABBR]]
    monthly = stats.monthly(log)
    for k in keys:
        summary.append([(k["name"], style_of[k["id"]]), (c[k["id"]], 0), (round(sh[k["id"]], 1), 0),
                        (stats.streaks(log, k["id"])[1], 0)] + [(v, 0) for v in monthly[k["id"]]])

    sheets = [("Days", _sheet(days, [12, 12, 30, 60])), ("Year grid", _sheet(grid, [5] + [14] * 12)),
              ("Summary", _sheet(summary, [18, 8, 9, 15] + [6] * 12))]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' +
                   "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                           for i in range(len(sheets))) + '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' +
                   "".join(f'<sheet name="{escape(n)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, (n, _) in enumerate(sheets)) +
                   '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
                   "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                           for i in range(len(sheets))) +
                   f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   '</Relationships>')
        z.writestr("xl/styles.xml", styles)
        for i, (_, xml) in enumerate(sheets):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", xml)


# ---------------------------------------------------------------- backup

def save_backup(path, doc):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)


def load_backup(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict) or not isinstance(doc.get("logs"), list):
        raise ValueError("This file is not a Pixa Desktop backup.")
    return doc
