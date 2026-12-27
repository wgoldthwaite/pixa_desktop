"""Statistics, streaks, trends, goals and the year recap. Pure functions over log dicts."""

import calendar
import datetime as dt

from .store import iso, today

MONTH_LETTERS = "JFMAMJJASOND"
MONTH_ABBR = [calendar.month_abbr[i] for i in range(1, 13)]
MONTH_NAMES = [calendar.month_name[i] for i in range(1, 13)]
WEEKDAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += dt.timedelta(days=1)


def year_bounds(year):
    return dt.date(year, 1, 1), dt.date(year, 12, 31)


def month_bounds(year, month):
    return dt.date(year, month, 1), dt.date(year, month, calendar.monthrange(year, month)[1])


def week_bounds(day, week_start=0):
    start = day - dt.timedelta(days=(day.weekday() - week_start) % 7)
    return start, start + dt.timedelta(days=6)


def elapsed_end(end):
    """Clamp a period end to today so 'completion' only counts days that happened."""
    return min(end, today())


def day_keys(log, day):
    e = log["days"].get(iso(day))
    return e.get("keys", []) if e else []


def key_ids(log):
    return [k["id"] for k in log["keys"]]


def counts(log, start, end):
    """Days per key in [start, end]; a day with two keys counts for both."""
    result = {k: 0 for k in key_ids(log)}
    for name, entry in log["days"].items():
        d = dt.date.fromisoformat(name)
        if start <= d <= end:
            for k in entry.get("keys", []):
                if k in result:
                    result[k] += 1
    return result


def logged_days(log, start, end):
    n = 0
    for name, entry in log["days"].items():
        if entry.get("keys") and start <= dt.date.fromisoformat(name) <= end:
            n += 1
    return n


def completion(log, start, end):
    end = elapsed_end(end)
    if end < start:
        return 0, 0
    total = (end - start).days + 1
    return logged_days(log, start, end), total


def shares(count_map):
    total = sum(count_map.values())
    if not total:
        return {k: 0.0 for k in count_map}
    return {k: 100.0 * v / total for k, v in count_map.items()}


def monthly(log):
    out = {k: [0] * 12 for k in key_ids(log)}
    for name, entry in log["days"].items():
        d = dt.date.fromisoformat(name)
        if d.year != log["year"]:
            continue
        for k in entry.get("keys", []):
            if k in out:
                out[k][d.month - 1] += 1
    return out


def monthly_share(log):
    """Percentage of each month's logged keys that went to each key: the trend view."""
    m = monthly(log)
    out = {k: [0.0] * 12 for k in m}
    for i in range(12):
        total = sum(v[i] for v in m.values())
        if total:
            for k in m:
                out[k][i] = 100.0 * m[k][i] / total
    return out


def weekday(log, start, end, week_start=0):
    out = {k: [0] * 7 for k in key_ids(log)}
    for name, entry in log["days"].items():
        d = dt.date.fromisoformat(name)
        if start <= d <= end:
            col = (d.weekday() - week_start) % 7
            for k in entry.get("keys", []):
                if k in out:
                    out[k][col] += 1
    return out


def weekday_labels(week_start=0):
    return [WEEKDAY_ABBR[(i + week_start) % 7] for i in range(7)]


def _hit(log, day, key_id):
    keys = day_keys(log, day)
    return (key_id in keys) if key_id else bool(keys)


def streaks(log, key_id=None):
    """(current, longest, longest_end) for a key, or for 'any key logged' when key_id is None.

    The current streak may end yesterday: today not being filled yet doesn't break it.
    """
    start, end = year_bounds(log["year"])
    end = elapsed_end(end)
    longest = run = 0
    longest_end = None
    for d in daterange(start, end):
        if _hit(log, d, key_id):
            run += 1
            if run > longest:
                longest, longest_end = run, d
        else:
            run = 0
    current = 0
    if end >= start:
        d = end
        if not _hit(log, d, key_id) and d == today():
            d -= dt.timedelta(days=1)
        while d >= start and _hit(log, d, key_id):
            current += 1
            d -= dt.timedelta(days=1)
    return current, longest, longest_end


def best_and_worst_month(log, key_id):
    m = monthly(log).get(key_id, [0] * 12)
    last = 12 if log["year"] < today().year else (today().month if log["year"] == today().year else 0)
    if not last or not any(m[:last]):
        return None, None
    span = m[:last]
    best = max(range(last), key=lambda i: span[i])
    worst = min(range(last), key=lambda i: span[i])
    return best, worst


def trend(log, key_id, window=30):
    """Count in the last `window` days vs the window before it."""
    end = elapsed_end(year_bounds(log["year"])[1])
    a_start = end - dt.timedelta(days=window - 1)
    b_end = a_start - dt.timedelta(days=1)
    b_start = b_end - dt.timedelta(days=window - 1)
    a = sum(1 for d in daterange(a_start, end) if key_id in day_keys(log, d))
    b = sum(1 for d in daterange(b_start, b_end) if key_id in day_keys(log, d))
    return a, b


def goal_period(log, goal, ref=None, week_start=0):
    ref = ref or today()
    if ref.year != log["year"]:
        ref = dt.date(log["year"], 12, 31) if ref.year > log["year"] else dt.date(log["year"], 1, 1)
    if goal["period"] == "month":
        return month_bounds(ref.year, ref.month)
    if goal["period"] == "week":
        return week_bounds(ref, week_start)
    return year_bounds(log["year"])


def goal_progress(log, goal, ref=None, week_start=0):
    """(count, target, achieved_on) — counts days that carry any of the goal's keys."""
    start, end = goal_period(log, goal, ref, week_start)
    wanted = set(goal.get("key_ids") or key_ids(log))
    n = 0
    achieved = None
    for d in daterange(start, end):
        if wanted.intersection(day_keys(log, d)):
            n += 1
            if achieved is None and n >= goal["target"]:
                achieved = d
    return n, goal["target"], achieved


def period_label(period, start):
    if period == "year":
        return str(start.year)
    if period == "month":
        return f"{MONTH_NAMES[start.month - 1]} {start.year}"
    end = start + dt.timedelta(days=6)
    return f"{start.day} {MONTH_ABBR[start.month - 1]} – {end.day} {MONTH_ABBR[end.month - 1]}"


def recap(logs, year):
    """Year-in-review across every log of a year."""
    out = {
        "year": year,
        "pixels": 0,
        "logs": len(logs),
        "notes": 0,
        "top_keys": [],  # (count, key name, color, log title)
        "longest": None,  # (days, key name, color, log title)
        "best_month": None,  # (month index, count)
        "busiest_weekday": None,
        "most_consistent_log": None,  # (percent, title)
    }
    per_month = [0] * 12
    per_wd = [0] * 7
    keys = []
    best_log = None
    for log in logs:
        for name, entry in log["days"].items():
            d = dt.date.fromisoformat(name)
            if entry.get("keys"):
                out["pixels"] += 1
                per_month[d.month - 1] += 1
                per_wd[d.weekday()] += 1
            if entry.get("note"):
                out["notes"] += 1
        c = counts(log, *year_bounds(year))
        for k in log["keys"]:
            keys.append((c[k["id"]], k["name"], k["color"], log["title"]))
            _, longest, _ = streaks(log, k["id"])
            if longest and (out["longest"] is None or longest > out["longest"][0]):
                out["longest"] = (longest, k["name"], k["color"], log["title"])
        done, total = completion(log, *year_bounds(year))
        if total:
            pct = 100.0 * done / total
            if best_log is None or pct > best_log[0]:
                best_log = (pct, log["title"])
    out["top_keys"] = sorted((k for k in keys if k[0]), key=lambda k: -k[0])[:5]
    if any(per_month):
        m = max(range(12), key=lambda i: per_month[i])
        out["best_month"] = (m, per_month[m])
    if any(per_wd):
        w = max(range(7), key=lambda i: per_wd[i])
        out["busiest_weekday"] = (calendar.day_name[w], per_wd[w])
    out["most_consistent_log"] = best_log
    out["per_month"] = per_month
    return out
