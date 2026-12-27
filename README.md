# Pixa Desktop

A year-in-pixels habit tracker and mood journal for the Linux desktop, modelled on the
[Pixa](https://www.pixaapp.com/) app. Every day is one colored pixel. Create a log for anything you
want to follow through the year (mood, a habit, books, workouts, sleep, your period…), give it your
own keys and colors, and color in each day. A movable widget keeps a log on your desktop, so you can
fill in today with one click.

Built for **Linux Mint (Cinnamon)**. It uses Python 3 + GTK 3, which Mint already ships, so there is
nothing extra to install. It also works on other GTK desktops (Ubuntu, Debian, Fedora, Arch…).

> Unofficial: this project is not affiliated with Pixa or Tulip Tech AB. Everything is free and your
> data stays on your computer.

## Install

```bash
git clone https://github.com/wgoldthwaite/pixa_desktop.git
cd pixa_desktop
./install.sh
```

The installer:

- checks for the GTK Python bindings and installs them with `apt` only if they are missing,
- copies the app to `~/.local/share/pixa_desktop/app` and adds a `pixa-desktop` launcher in `~/.local/bin`,
- adds **Pixa** to the application menu,
- adds an autostart entry so your widgets appear every time you log in,
- starts Pixa. A widget appears at the top right of the desktop, ready to drag wherever you like.

To update, run `git pull && ./install.sh` again. Your data is kept.
To uninstall, run `./uninstall.sh` (it keeps your logs; add `--purge` to delete them too).

## The desktop widget

By default the widget lists **every log of the current year**. Each row shows the log's name, its last
7 days as pixels (today outlined), and the current streak 🔥. Adding or deleting a log grows or shrinks
the widget.

| Action | How |
| --- | --- |
| Move it | Drag it anywhere. The position is remembered. |
| Fill a day | Click a pixel and choose up to 4 keys, a note and a photo |
| Open a log in the app | Click its name |
| Options | Right-click: change the view, lock the position, add another widget, remove it |

Other views (right-click → *View*) show a single log, like Pixa's home-screen widgets:

- **Small**: today's square, plus the last 7 days
- **Medium**: the last 5 days of the last 6 months
- **Large**: the last 5 days of every month
- **Year**: the full 12 × 31 year in pixels

You can place as many widgets as you like
(**Profile → Desktop widgets**, or right-click → *Add another widget*).

## Features

**Logs and keys**
- One canvas per year: January to December across, days 1–31 down, one pixel per day
- Your own keys with any color: a Pixa-style pastel palette, a color wheel, or a hex code
- Up to **4 keys per day**, shown as a split pixel
- Emoji in log titles
- Notes and photos on any day, plus a **Notes** overview of every note in a log
- **Fill multiple days in one go**: drag across pixels, or Ctrl+click to pick days, then fill them all
- **Highlight** one key to see only its days
- **Undo** (Ctrl+Z)
- **Year grid ⇄ calendar view** toggle, with weeks starting on Monday or Sunday
- Duplicate logs; reorder them
- *Start next year with a fresh canvas*: copies this year's logs and keys into new logs for next year
- 12 inspiration **templates**: rate my day, mood, reading, gym, health, period, sleep, water, anxiety, running, no spend, meditation

**Statistics and insights**
- Year / Month / Week view, with navigation between periods
- Days logged, completion rate, current and longest streak
- Days per key (bar chart) and share of each key (donut)
- *Your year*: each key month by month (line chart)
- **Trends**: how your mix of keys changes over time, plus the last 30 days compared with the 30 days before
- By weekday (stacked bars)
- Highs, lows and streaks per key: best and lowest month, current and longest streak
- **Goals**: for example "Gym 100 times", per week, month or year, counting chosen keys, with a progress bar and the date you achieved it
- **Year recap**: pixels colored, most tracked keys, longest streak, busiest month and weekday, most consistent log. Save it as a shareable image.

**Sharing and export**
- Share a **month or year** as a PNG with a **solid or transparent** background, or copy it to the clipboard
- Export to **Excel** (`.xlsx` with a day list, a colored year grid and a summary sheet), **PDF** (grid, statistics and notes) and **CSV**
- Full **backup and restore** (JSON)

**Everything else**
- Daily reminder notification at a time you choose: "Did you fill out your logs today?"
- Light, dark, or follow the system theme
- Start with your computer (on/off)

## Where things live

| What | Where |
| --- | --- |
| Your data | `~/.local/share/pixa_desktop/data.json` (photos in `photos/`) |
| Program | `~/.local/share/pixa_desktop/app` |
| Launcher | `~/.local/bin/pixa-desktop` (`--hidden` shows only the widgets; `--quit` stops it) |
| Autostart | `~/.config/autostart/pixa-desktop.desktop` |

## Development

```bash
dev/simulate.sh            # run from the checkout with demo data (does not touch your real data)
dev/simulate.sh --fresh    # start over with new demo data
dev/simulate.sh --quit
python3 -m unittest discover -s tests
```

Layout: `store.py` (data model, undo, persistence), `stats.py` (streaks, trends, goals, recap),
`drawing.py` (Cairo rendering of pixels, grids and charts), `widget.py` (desktop widget),
`main_window.py` (the app), `day_editor.py`, `export.py`, `templates.py`.
