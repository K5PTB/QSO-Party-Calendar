#!/usr/bin/env python3
"""Build the calendar file from the State QSO Party Google sheet.

Usage: scripts/build.py 2027-State-QSO-Parties.ics
"""
import re
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

YEAR = 2027
SHEET = ("https://docs.google.com/spreadsheets/d/e/2PACX-1vTav3mnE240lRPPs1RRySJ2QRPJsgq3-ZKCYRAgfLZmwS5uAU"
         "_CTh03Mw94LFzafiZeOSwqEscAyI9x/pubhtml/sheet?headers=false&gid=771161833")

# Mistakes in the sheet: (contest, start date, start, end date, end) -> corrected end date
FIXES = {("Oklahoma QSO Party", "3/14/2027", "1400Z", "3/15/2027", "2200Z"): "3/14/2027"}

# Dead links in the sheet -> working link for the same contest
LINKS = {
    "http://www.w1wqm.org/nhqso/": "https://w1wqm.org/nh-qso-party/",
    "http://www.neqp.org/index.html": "https://neqp.org/",
}


class Table(HTMLParser):
    """Collect every table row as a list of (text, link) cells."""

    def __init__(self):
        super().__init__()
        self.rows, self.cell, self.href = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag == "td" and self.rows:
            self.cell, self.href = "", None
        elif tag == "a" and self.cell is not None:
            self.href = dict(attrs).get("href")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.rows[-1].append((self.cell.strip(), self.href))
            self.cell = None


def when(date, time):
    """2400Z becomes 0000Z on the next day."""
    return datetime.strptime(date, "%m/%d/%Y") + timedelta(hours=int(time[:2]), minutes=int(time[2:4]))


def stamp(t):
    return t.strftime("%Y%m%dT%H%M%SZ")


def escape(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """Calendar files allow at most 75 bytes per line; longer lines continue after a space."""
    data, parts = line.encode(), []
    while len(data) > (limit := 74 if parts else 75):
        while data[limit] & 0xC0 == 0x80:
            limit -= 1
        parts.append(data[:limit])
        data = data[limit:]
    return b"\r\n ".join(parts + [data])


def main(out):
    table = Table()
    with urllib.request.urlopen(SHEET, timeout=30) as page:
        table.feed(page.read().decode("utf-8"))

    events = []
    for row in table.rows:
        if len(row) < 5 or not re.fullmatch(r"\d+/\d+/\d{4}", row[0][0]):
            continue
        d1, t1, d2, t2, name = (cell[0] for cell in row[:5])
        d2 = FIXES.get((name, d1, t1, d2, t2), d2)
        link = row[4][1]
        if link and "google.com/url" in link:
            link = parse_qs(urlparse(link).query)["q"][0]
        start, end = when(d1, t1), when(d2, t2)
        if not timedelta(0) < end - start <= timedelta(hours=48) or start.year != YEAR:
            sys.exit(f"Check this row in the sheet: {name}, {d1} {t1} to {d2} {t2}")
        events.append((start, name, end, f"{d1} {t1} to {d2} {t2} (UTC)", LINKS.get(link, link)))
    if not events:
        sys.exit("No contests found: has the sheet moved or changed layout?")
    events.sort(key=lambda e: e[:2])

    total, seen = Counter(e[1] for e in events), Counter()
    now = datetime.now(timezone.utc)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//State QSO Party Calendar//{YEAR}//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{YEAR} State QSO Parties"]
    for start, name, end, notes, link in events:
        seen[name] += 1
        if total[name] > 1:
            notes = f"Session {seen[name]} of {total[name]}\n{notes}"
        if link:
            notes += f"\n{link}"
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        lines += ["BEGIN:VEVENT", f"UID:{YEAR}-{slug}-{seen[name]}@state-qso-party-calendar",
                  f"DTSTAMP:{stamp(now)}", f"DTSTART:{stamp(start)}", f"DTEND:{stamp(end)}",
                  f"SUMMARY:{escape(name)}", f"DESCRIPTION:{escape(notes)}"]
        if link:
            lines.append(f"URL:{link}")
        lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    with open(out, "wb") as f:
        f.write(b"\r\n".join(fold(line) for line in lines) + b"\r\n")
    print(f"{out}: {len(events)} sessions, {len(total)} contests")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
