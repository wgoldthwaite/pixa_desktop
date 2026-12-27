"""Run with: python3 -m unittest discover -s tests"""

import datetime as dt
import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMP = tempfile.mkdtemp(prefix="pixa_test_")
os.environ["PIXA_DATA_DIR"] = TMP
os.environ["PIXA_TODAY"] = "2026-03-10"

from pixa_desktop import export, stats  # noqa: E402
from pixa_desktop.store import Store  # noqa: E402

D = dt.date


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(TMP, f"{self.id()}.json")
        self.store = Store(self.path)
        self.log = self.store.create_log("gym log", 2026, [
            {"name": "upper", "color": "#B48CC8"}, {"name": "lower", "color": "#8DBA87"},
            {"name": "cardio", "color": "#8FBCD4"}, {"name": "rest", "color": "#E0E0E0"},
            {"name": "stretch", "color": "#FFF6A8"}])
        self.k = [k["id"] for k in self.log["keys"]]

    def test_persist_and_reload(self):
        self.store.set_days(self.log["id"], [D(2026, 1, 1)], keys=[self.k[0]], note="first")
        again = Store(self.path)
        e = again.entry(again.log(self.log["id"]), D(2026, 1, 1))
        self.assertEqual(e, {"keys": [self.k[0]], "note": "first"})

    def test_four_key_limit(self):
        self.store.set_days(self.log["id"], [D(2026, 1, 2)], keys=self.k, mode="set")
        self.assertEqual(len(self.store.day_keys(self.log, D(2026, 1, 2))), 4)

    def test_toggle_and_empty_day_removed(self):
        lid = self.log["id"]
        self.store.set_days(lid, [D(2026, 1, 3)], keys=[self.k[1]], mode="toggle")
        self.store.set_days(lid, [D(2026, 1, 3)], keys=[self.k[1]], mode="toggle")
        self.assertNotIn("2026-01-03", self.log["days"])

    def test_multi_day_fill_and_undo(self):
        lid = self.log["id"]
        days = [D(2026, 2, d) for d in range(1, 6)]
        self.store.set_days(lid, days, keys=[self.k[2]])
        self.assertEqual(stats.counts(self.log, D(2026, 2, 1), D(2026, 2, 28))[self.k[2]], 5)
        self.assertTrue(self.store.undo(lid))
        self.assertEqual(self.log["days"], {})
        self.assertFalse(self.store.can_undo(lid))

    def test_delete_key_cleans_days_and_goals(self):
        lid = self.log["id"]
        self.store.set_days(lid, [D(2026, 1, 4)], keys=[self.k[0]])
        self.store.set_days(lid, [D(2026, 1, 5)], keys=[self.k[0], self.k[1]])
        self.store.add_goal(lid, "g", 10, "year", [self.k[0], self.k[1]])
        self.store.delete_key(lid, self.k[0])
        self.assertNotIn("2026-01-04", self.log["days"])
        self.assertEqual(self.store.day_keys(self.log, D(2026, 1, 5)), [self.k[1]])
        self.assertEqual(self.log["goals"][0]["key_ids"], [self.k[1]])

    def test_duplicate_to_next_year_keeps_keys_not_days(self):
        self.store.set_days(self.log["id"], [D(2026, 1, 1)], keys=[self.k[0]])
        new = self.store.duplicate_log(self.log["id"], year=2027)
        self.assertEqual(new["year"], 2027)
        self.assertEqual(new["days"], {})
        self.assertEqual([k["name"] for k in new["keys"]], [k["name"] for k in self.log["keys"]])

    def test_widgets_default_to_list_and_old_widgets_migrate_once(self):
        w = self.store.add_widget(self.log["id"])
        self.assertEqual(w["size"], "list")
        self.store.update_widget(w["id"], size="year")
        self.assertEqual(Store(self.path).widgets()[0]["size"], "year")  # user choice survives reload
        with open(self.path) as fh:
            doc = json.load(fh)
        del doc["settings"]["widget_list_view"]  # a data file from before the list view
        doc["settings"]["widgets"][0]["size"] = "medium"
        with open(self.path, "w") as fh:
            json.dump(doc, fh)
        self.assertEqual(Store(self.path).widgets()[0]["size"], "list")

    def test_delete_log_removes_its_widgets(self):
        self.store.add_widget(self.log["id"])
        self.store.delete_log(self.log["id"])
        self.assertEqual(self.store.widgets(), [])


class StatsTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(os.path.join(TMP, f"{self.id()}.json"))
        self.log = self.store.create_log("mood", 2026, [{"name": "good", "color": "#7DB87F"},
                                                        {"name": "bad", "color": "#F5525E"}])
        self.good, self.bad = [k["id"] for k in self.log["keys"]]
        lid = self.log["id"]
        # Jan 1-10 good, Jan 11 bad, Mar 1-9 good (today is Mar 10, unfilled).
        self.store.set_days(lid, [D(2026, 1, d) for d in range(1, 11)], keys=[self.good])
        self.store.set_days(lid, [D(2026, 1, 11)], keys=[self.bad])
        self.store.set_days(lid, [D(2026, 3, d) for d in range(1, 10)], keys=[self.good])

    def test_counts_and_shares(self):
        c = stats.counts(self.log, *stats.year_bounds(2026))
        self.assertEqual(c, {self.good: 19, self.bad: 1})
        self.assertAlmostEqual(stats.shares(c)[self.good], 95.0)

    def test_completion_only_counts_elapsed_days(self):
        done, total = stats.completion(self.log, *stats.year_bounds(2026))
        self.assertEqual((done, total), (20, 31 + 28 + 10))

    def test_streaks(self):
        cur, longest, end = stats.streaks(self.log)
        self.assertEqual(longest, 11)
        self.assertEqual(end, D(2026, 1, 11))
        # Today (Mar 10) isn't filled yet, so the current streak still counts Mar 1-9.
        self.assertEqual(cur, 9)
        self.assertEqual(stats.streaks(self.log, self.good)[:2], (9, 10))

    def test_monthly_and_trend(self):
        m = stats.monthly(self.log)
        self.assertEqual(m[self.good][:3], [10, 0, 9])
        self.assertEqual(stats.monthly_share(self.log)[self.bad][0], 100 / 11)
        a, b = stats.trend(self.log, self.good, window=30)
        # Last 30 days = Feb 9..Mar 10; the 30 before = Jan 10..Feb 8 (Jan 10 is good).
        self.assertEqual((a, b), (9, 1))

    def test_weekday_start(self):
        wd = stats.weekday(self.log, *stats.year_bounds(2026), week_start=6)
        # Jan 4 2026 is a Sunday -> first column when weeks start on Sunday.
        self.assertGreaterEqual(wd[self.good][0], 1)
        self.assertEqual(stats.weekday_labels(6)[0], "Sun")

    def test_goal_progress(self):
        goal = {"title": "g", "target": 15, "period": "year", "key_ids": [self.good]}
        n, target, achieved = stats.goal_progress(self.log, goal)
        self.assertEqual((n, target, achieved), (19, 15, D(2026, 3, 5)))
        month_goal = dict(goal, period="month", target=5)
        self.assertEqual(stats.goal_progress(self.log, month_goal)[0], 9)

    def test_recap(self):
        r = stats.recap([self.log], 2026)
        self.assertEqual(r["pixels"], 20)
        self.assertEqual(r["top_keys"][0][1], "good")
        self.assertEqual(r["longest"][0], 10)
        self.assertEqual(r["best_month"], (0, 11))


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(os.path.join(TMP, f"{self.id()}.json"))
        self.log = self.store.create_log("reading📖", 2026, [{"name": "read", "color": "#FA9BE6"}])
        k = self.log["keys"][0]["id"]
        self.store.set_days(self.log["id"], [D(2026, 1, 1), D(2026, 1, 2)], keys=[k])
        self.store.set_days(self.log["id"], [D(2026, 1, 2)], note="Great book, <and> “quotes”")

    def test_csv(self):
        p = os.path.join(TMP, "out.csv")
        export.save_csv(p, self.log)
        lines = open(p, encoding="utf-8").read().splitlines()
        self.assertEqual(lines[0], "date,weekday,keys,note")
        self.assertEqual(len(lines), 3)

    def test_xlsx_is_valid_zip_with_sheets(self):
        p = os.path.join(TMP, "out.xlsx")
        export.save_xlsx(p, self.log)
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            self.assertIn("xl/worksheets/sheet3.xml", names)
            self.assertIn("&lt;and&gt;", z.read("xl/worksheets/sheet1.xml").decode())
            import xml.dom.minidom
            for n in names:
                if n.endswith(".xml") or n.endswith(".rels"):
                    xml.dom.minidom.parseString(z.read(n))

    def test_pdf_png_and_recap(self):
        pdf, png, rec = (os.path.join(TMP, n) for n in ("o.pdf", "o.png", "r.png"))
        export.save_pdf(pdf, self.log)
        export.save_share_png(png, self.log, mode="month", month=1, transparent=True)
        export.save_recap_png(rec, stats.recap([self.log], 2026))
        self.assertTrue(open(pdf, "rb").read(5) == b"%PDF-")
        for p in (png, rec):
            self.assertEqual(open(p, "rb").read(8), b"\x89PNG\r\n\x1a\n")

    def test_backup_roundtrip(self):
        p = os.path.join(TMP, "backup.json")
        export.save_backup(p, self.store.doc)
        self.assertEqual(export.load_backup(p)["logs"][0]["title"], "reading📖")
        with open(p, "w") as fh:
            json.dump({"nope": 1}, fh)
        with self.assertRaises(ValueError):
            export.load_backup(p)


if __name__ == "__main__":
    unittest.main()
