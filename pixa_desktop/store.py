"""Data model and persistence.

Everything lives in a single JSON document under $XDG_DATA_HOME/pixa_desktop.
A log is a year-long canvas: one pixel per day, colored by up to four keys.
"""

import copy
import datetime as dt
import json
import os
import shutil
import tempfile
import uuid

MAX_KEYS_PER_DAY = 4
SCHEMA_VERSION = 1


def data_dir():
    base = os.environ.get("PIXA_DATA_DIR")
    if base:
        return base
    xdg = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(xdg, "pixa_desktop")


def new_id():
    return uuid.uuid4().hex[:12]


def iso(day):
    return day.isoformat()


def parse_day(text):
    return dt.date.fromisoformat(text)


def today():
    override = os.environ.get("PIXA_TODAY")
    if override:
        return dt.date.fromisoformat(override)
    return dt.date.today()


DEFAULT_SETTINGS = {
    "week_start": 0,  # 0 = Monday, 6 = Sunday
    "theme": "light",  # light | dark | system
    "reminder_enabled": False,
    "reminder_time": "20:00",
    "last_reminder": None,
    "home_year": None,
    "autostart": True,
    "widgets": [],
}


class Store:
    """Owns the document, notifies listeners on change, and keeps an undo stack."""

    def __init__(self, path=None):
        self.dir = data_dir()
        self.path = path or os.path.join(self.dir, "data.json")
        self.photo_dir = os.path.join(self.dir, "photos")
        self._listeners = []
        self._undo = []
        self.doc = self._load()

    # ---------- persistence ----------
    def _empty(self):
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        settings["widget_list_view"] = True  # new data never needs the 1.1 widget migration
        return {"version": SCHEMA_VERSION, "settings": settings, "logs": []}

    def _load(self):
        if not os.path.exists(self.path):
            return self._empty()
        try:
            with open(self.path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            # Keep the unreadable file around rather than silently losing it.
            shutil.copy(self.path, self.path + ".corrupt")
            return self._empty()
        return self._normalise(doc)

    def _normalise(self, doc):
        doc.setdefault("version", SCHEMA_VERSION)
        settings = doc.setdefault("settings", {})
        for k, v in DEFAULT_SETTINGS.items():
            settings.setdefault(k, copy.deepcopy(v))
        if not settings.get("widget_list_view"):
            # 1.1: widgets show the list of all logs by default.
            for w in settings["widgets"]:
                w["size"] = "list"
            settings["widget_list_view"] = True
        for log in doc.setdefault("logs", []):
            log.setdefault("id", new_id())
            log.setdefault("title", "Untitled log")
            log.setdefault("year", today().year)
            log.setdefault("keys", [])
            log.setdefault("days", {})
            log.setdefault("goals", [])
            log.setdefault("view", "year")
            log.setdefault("highlight", None)
        return doc

    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".data-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.doc, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def replace_document(self, doc):
        self.doc = self._normalise(doc)
        self._undo.clear()
        self.changed("all")

    # ---------- change notification ----------
    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def changed(self, what=None, save=True):
        if save:
            self.save()
        for fn in list(self._listeners):
            fn(what)

    # ---------- settings ----------
    @property
    def settings(self):
        return self.doc["settings"]

    def set_setting(self, key, value):
        self.settings[key] = value
        self.changed("settings")

    # ---------- logs ----------
    @property
    def logs(self):
        return self.doc["logs"]

    def log(self, log_id):
        for log in self.logs:
            if log["id"] == log_id:
                return log
        return None

    def logs_for_year(self, year):
        return [l for l in self.logs if l["year"] == year]

    def years(self):
        years = {l["year"] for l in self.logs}
        years.add(today().year)
        return sorted(years)

    def create_log(self, title, year, keys=(), goals=()):
        log = {
            "id": new_id(),
            "title": title,
            "year": year,
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "keys": [{"id": new_id(), "name": k["name"], "color": k["color"]} for k in keys],
            "days": {},
            "goals": [],
            "view": "year",
            "highlight": None,
        }
        names = {k["name"]: k["id"] for k in log["keys"]}
        for g in goals:
            log["goals"].append({
                "id": new_id(),
                "title": g["title"],
                "emoji": g.get("emoji", "💯"),
                "target": g["target"],
                "period": g.get("period", "year"),
                "key_ids": [names[n] for n in g.get("keys", []) if n in names],
            })
        self.logs.append(log)
        self.changed("logs")
        return log

    def duplicate_log(self, log_id, year=None, with_days=False):
        src = self.log(log_id)
        log = copy.deepcopy(src)
        log["id"] = new_id()
        log["created"] = dt.datetime.now().isoformat(timespec="seconds")
        if year is not None:
            log["year"] = year
        if not with_days:
            log["days"] = {}
        if year is None:
            log["title"] = src["title"] + " copy"
        log["highlight"] = None
        self.logs.insert(self.logs.index(src) + 1, log)
        self.changed("logs")
        return log

    def update_log(self, log_id, **fields):
        self.log(log_id).update(fields)
        self.changed(("log", log_id))

    def delete_log(self, log_id):
        self.doc["logs"] = [l for l in self.logs if l["id"] != log_id]
        self.settings["widgets"] = [w for w in self.settings["widgets"] if w.get("log_id") != log_id]
        self._undo = [u for u in self._undo if u[0] != log_id]
        self.changed("logs")

    def move_log(self, log_id, delta):
        log = self.log(log_id)
        same_year = [l for l in self.logs if l["year"] == log["year"]]
        i = same_year.index(log)
        j = i + delta
        if not 0 <= j < len(same_year):
            return
        other = same_year[j]
        a, b = self.logs.index(log), self.logs.index(other)
        self.logs[a], self.logs[b] = self.logs[b], self.logs[a]
        self.changed("logs")

    # ---------- keys ----------
    def key(self, log, key_id):
        for k in log["keys"]:
            if k["id"] == key_id:
                return k
        return None

    def add_key(self, log_id, name, color):
        key = {"id": new_id(), "name": name, "color": color}
        self.log(log_id)["keys"].append(key)
        self.changed(("log", log_id))
        return key

    def update_key(self, log_id, key_id, name, color):
        key = self.key(self.log(log_id), key_id)
        key["name"], key["color"] = name, color
        self.changed(("log", log_id))

    def move_key(self, log_id, key_id, delta):
        keys = self.log(log_id)["keys"]
        i = next(n for n, k in enumerate(keys) if k["id"] == key_id)
        j = i + delta
        if 0 <= j < len(keys):
            keys[i], keys[j] = keys[j], keys[i]
            self.changed(("log", log_id))

    def delete_key(self, log_id, key_id):
        log = self.log(log_id)
        log["keys"] = [k for k in log["keys"] if k["id"] != key_id]
        for day in list(log["days"]):
            entry = log["days"][day]
            entry["keys"] = [k for k in entry.get("keys", []) if k != key_id]
            if self._entry_empty(entry):
                del log["days"][day]
        for goal in log["goals"]:
            goal["key_ids"] = [k for k in goal["key_ids"] if k != key_id]
        if log.get("highlight") == key_id:
            log["highlight"] = None
        self._undo = [u for u in self._undo if u[0] != log_id]
        self.changed(("log", log_id))

    # ---------- days ----------
    @staticmethod
    def _entry_empty(entry):
        return not entry.get("keys") and not entry.get("note") and not entry.get("photo")

    def entry(self, log, day):
        return log["days"].get(iso(day) if isinstance(day, dt.date) else day)

    def day_keys(self, log, day):
        e = self.entry(log, day)
        return e.get("keys", []) if e else []

    def _snapshot(self, log, days):
        return {d: copy.deepcopy(log["days"].get(d)) for d in days}

    def set_days(self, log_id, days, keys=None, note=None, photo=None, mode="set", record=True):
        """Edit one or more days.

        mode 'set' replaces the day's keys, 'toggle' toggles each given key,
        'add' adds keys (respecting the four-key limit).
        """
        log = self.log(log_id)
        names = [iso(d) if isinstance(d, dt.date) else d for d in days]
        if record:
            self._undo.append((log_id, self._snapshot(log, names)))
            del self._undo[:-200]
        for name in names:
            entry = copy.deepcopy(log["days"].get(name) or {"keys": []})
            if keys is not None:
                current = list(entry.get("keys", []))
                if mode == "set":
                    current = list(keys)
                elif mode == "toggle":
                    for k in keys:
                        if k in current:
                            current.remove(k)
                        else:
                            current.append(k)
                elif mode == "add":
                    for k in keys:
                        if k not in current:
                            current.append(k)
                entry["keys"] = current[:MAX_KEYS_PER_DAY]
            if note is not None:
                entry["note"] = note.strip()
                if not entry["note"]:
                    entry.pop("note")
            if photo is not None:
                if photo == "":
                    entry.pop("photo", None)
                else:
                    entry["photo"] = photo
            if self._entry_empty(entry):
                log["days"].pop(name, None)
            else:
                log["days"][name] = entry
        self.changed(("log", log_id))

    def can_undo(self, log_id):
        return any(u[0] == log_id for u in self._undo)

    def undo(self, log_id):
        for i in range(len(self._undo) - 1, -1, -1):
            if self._undo[i][0] == log_id:
                _, snap = self._undo.pop(i)
                log = self.log(log_id)
                for name, entry in snap.items():
                    if entry is None:
                        log["days"].pop(name, None)
                    else:
                        log["days"][name] = entry
                self.changed(("log", log_id))
                return True
        return False

    def import_photo(self, src):
        os.makedirs(self.photo_dir, exist_ok=True)
        ext = os.path.splitext(src)[1].lower() or ".jpg"
        name = new_id() + ext
        shutil.copy(src, os.path.join(self.photo_dir, name))
        return name

    def photo_path(self, name):
        return os.path.join(self.photo_dir, name)

    # ---------- goals ----------
    def add_goal(self, log_id, title, target, period, key_ids, emoji="💯"):
        goal = {"id": new_id(), "title": title, "target": int(target), "period": period,
                "key_ids": list(key_ids), "emoji": emoji}
        self.log(log_id)["goals"].append(goal)
        self.changed(("log", log_id))
        return goal

    def update_goal(self, log_id, goal_id, **fields):
        for g in self.log(log_id)["goals"]:
            if g["id"] == goal_id:
                g.update(fields)
        self.changed(("log", log_id))

    def delete_goal(self, log_id, goal_id):
        log = self.log(log_id)
        log["goals"] = [g for g in log["goals"] if g["id"] != goal_id]
        self.changed(("log", log_id))

    # ---------- widgets ----------
    def widgets(self):
        return self.settings["widgets"]

    def add_widget(self, log_id, size="list", x=None, y=None):
        w = {"id": new_id(), "log_id": log_id, "size": size, "x": x, "y": y, "locked": False}
        self.settings["widgets"].append(w)
        self.changed("widgets")
        return w

    def update_widget(self, widget_id, save=True, notify=True, **fields):
        for w in self.settings["widgets"]:
            if w["id"] == widget_id:
                w.update(fields)
        if notify:
            self.changed("widgets", save=save)
        elif save:
            self.save()

    def remove_widget(self, widget_id):
        self.settings["widgets"] = [w for w in self.settings["widgets"] if w["id"] != widget_id]
        self.changed("widgets")
