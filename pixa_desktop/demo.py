"""Example data (`pixa-desktop --demo`): the logs from Pixa's screenshots, filled up to today."""

import datetime as dt
import random

from .stats import daterange
from .store import iso, today
from .templates import TEMPLATES, template_keys

NOTES = ["Great walk by the river", "Long day at work", "Finished my book!", "Dinner with friends",
         "Slept badly", "Lazy Sunday", "Felt really productive", "Rainy, stayed in"]


def seed(store, year=None):
    rng = random.Random(7)
    year = year or today().year
    end = min(today(), dt.date(year, 12, 31))
    by_title = {t["title"]: t for t in TEMPLATES}
    for title, weights, gap in (("rate my day⭐", [30, 40, 18, 8, 4], 0.04),
                                ("reading log📖", [62, 38], 0.03),
                                ("gym log🏋️", [34, 33, 33], 0.55),
                                ("health log🧘", [78, 5, 2, 5, 4, 3, 3], 0.02)):
        tpl = by_title[title]
        log = store.create_log(title, year, template_keys(tpl), tpl.get("goals", ()))
        keys = [k["id"] for k in log["keys"]]
        for d in daterange(dt.date(year, 1, 1), end):
            if d == end or rng.random() < gap:
                continue
            chosen = rng.choices(keys, weights)[0]
            entry = {"keys": [chosen]}
            if title == "gym log🏋️" and rng.random() < 0.12:
                entry["keys"].append(rng.choice([k for k in keys if k != chosen]))
            if title == "rate my day⭐" and rng.random() < 0.06:
                entry["note"] = rng.choice(NOTES)
            log["days"][iso(d)] = entry
    store.changed("logs")
