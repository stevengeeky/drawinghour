#!/usr/bin/env python3
"""Rebuild the dates on the site from the live event pages.
Luma events come from my public calendar feed; other listings from events-elsewhere.txt.
If a page can't be read, its last known details stay up and the run exits 1 so someone hears about it."""
import datetime as dt, html, json, pathlib, re, sys, urllib.request
from zoneinfo import ZoneInfo
HERE = pathlib.Path(__file__).resolve().parent
FEED = "https://api.lu.ma/ics/get?entity=calendar&id=cal-SBTrTJsz0HdP2PG"
TZ = ZoneInfo("America/Indiana/Indianapolis")

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")

def event_data(page):
    for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try: data = json.loads(block)
        except ValueError: continue
        for d in data if isinstance(data, list) else [data]:
            if isinstance(d, dict) and "startDate" in d and "endDate" in d: return d
    raise ValueError("no event details on the page")

def price(d):
    offers = d.get("offers") or []
    offers = offers if isinstance(offers, list) else [offers]
    nums = [float(o[k]) for o in offers for k in ("lowPrice", "price") if o.get(k) not in (None, "")]
    return min(nums) if nums else None

def details(url, venue, page):
    d = event_data(page)
    if "Cancelled" in str(d.get("eventStatus", "")): return None
    start, end = (dt.datetime.fromisoformat(d[k].replace("Z", "+00:00").replace(".000", "")) for k in ("startDate", "endDate"))
    if end - start > dt.timedelta(hours=24):
        raise ValueError("this link covers several dates; use the link for one date")
    loc = d.get("location") or {}
    if isinstance(loc, list): loc = loc[0] if loc else {}
    addr = loc.get("address") or {}
    city = addr.get("addressLocality", "") if isinstance(addr, dict) else ""
    name = html.unescape(str(d.get("name", ""))).split(",")[0].strip()
    return dict(url=url, name=name, start=start.isoformat(), end=end.isoformat(), city=city, price=price(d),
                venue=venue or re.sub(r",? LLC$", "", loc.get("name", "")))

def luma_events(ics):
    if "BEGIN:VCALENDAR" not in ics: raise ValueError("the Luma feed was not a calendar")
    ics = re.sub(r"\r?\n[ \t]", "", ics)
    out = []
    for ev in ics.split("BEGIN:VEVENT")[1:]:
        link = re.search(r"https://(?:luma\.com|lu\.ma)/[\w-]+", ev)
        end = re.search(r"DTEND[^:]*:(\d{8}T\d{6})Z", ev)
        if link and end and "STATUS:CANCELLED" not in ev:
            out.append((link[0], dt.datetime.strptime(end[1], "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)))
    return out

def collect(old, now, get=fetch):
    """Returns (events, problems). A link that fails keeps its old entry."""
    known, problems, wanted = {e["url"]: e for e in old}, [], []
    try: wanted += [(u, "") for u, end in luma_events(get(FEED)) if end > now]
    except Exception as e:
        problems.append(f"Luma feed: {e}")
        wanted += [(u, "") for u in known if "luma.com" in u or "lu.ma" in u]
    for line in (HERE / "events-elsewhere.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            u, _, v = line.partition("|"); wanted.append((u.strip(), v.strip()))
    events = []
    for url, venue in dict(wanted).items():
        try:
            page = get(url)
            if "luma.com" in url and '"visibility":"private"' in page: continue
            e = details(url, venue, page)
        except Exception as ex:
            problems.append(f"{url}: {ex}"); e = known.get(url)
        if e and dt.datetime.fromisoformat(e["end"]) > now: events.append(e)
    return sorted(events, key=lambda e: e["start"]), problems

def by_hand(events, now):
    """Nights with no ticket page yet, from dates-without-tickets.txt. Kept out of events.json, which only holds what a page said."""
    taken = {dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date() for e in events}
    out, f = [], HERE / "dates-without-tickets.txt"
    for line in f.read_text().splitlines() if f.exists() else []:
        if not line.strip() or line.startswith("#"): continue
        start, venue, city, words = (x.strip() for x in line.split("|"))
        a = dt.datetime.fromisoformat(start).replace(tzinfo=TZ)
        # No end time is known: the row stays up until the day is over, and the page never shows an end.
        end = a.replace(hour=23, minute=59)
        if end > now and a.date() not in taken:
            out.append(dict(url="", start=a.isoformat(), end=end.isoformat(), venue=venue, city=city, words=words))
    return out

def clock(t, half=True):
    s = f"{t.hour % 12 or 12}" + (f":{t.minute:02d}" if t.minute else "")
    return s + (" am" if t.hour < 12 else " pm") if half else s

def row(e):
    a, b = (dt.datetime.fromisoformat(e[k]).astimezone(TZ) for k in ("start", "end"))
    when = f"{clock(a, (a.hour < 12) != (b.hour < 12))} to {clock(b)}"
    where = e["venue"] + (f", {e['city']}" if e["city"] else "")
    if not e["url"]:
        x = html.escape
        return (f'<li data-end="{x(e["end"])}"><b>{a:%a} {a.day} {a:%B}</b>'
                f'<span>{x(clock(a))} at {x(where)}. {x(e["words"])}</span></li>')
    p = e["price"]
    cost = "" if p is None else " Free." if p == 0 else f" ${p:.2f} with fees.".replace(".00", "") if "eventbrite" in e["url"] else f" ${p:.2f}.".replace(".00", "")
    if "eventbrite" in e["url"]:
        name = e.get("name", "")
        # The night is the Drawing Hour; when the host's listing uses another title, say it so people find it by either name.
        cost += (f" The ticket page calls it {name}. Choose {a:%a} {a.day} there." if name and "drawing hour" not in name.lower()
                 else f" Choose {a:%a} {a.day} on the ticket page.")
    # Why that night: the first of its weekday in January is the year's fresh start (Dai, Milkman & Riis 2014).
    if a.month == 1 and a.day <= 7: cost += f" The first {a:%A} of the year."
    x = html.escape
    return (f'<li data-end="{x(e["end"])}"><b>{a:%a} {a.day} {a:%B}</b><span>{x(when)} at {x(where)}.{x(cost)}</span>'
            f'<a class="btn" href="{x(e["url"])}">{"Save a seat" if p == 0 else "Get a ticket"}</a></li>')

def render(page, events):
    new, n = re.subn(r"<!--events-->.*?<!--/events-->", lambda _: "<!--events-->\n" + "\n".join(map(row, events)) + "\n<!--/events-->", page, flags=re.S)
    if n != 1: raise SystemExit("the events markers are missing from index.html; nothing was changed")
    return new

if __name__ == "__main__":
    cache, page = HERE / "events.json", HERE / "index.html"
    old = json.loads(cache.read_text()) if cache.exists() else []
    now = dt.datetime.now(dt.timezone.utc)
    events, problems = collect(old, now)
    shown = sorted(events + by_hand(events, now), key=lambda e: dt.datetime.fromisoformat(e["start"]))
    before = page.read_text(); after = render(before, shown)
    if after != before: page.write_text(after)
    cache.write_text(json.dumps(events, indent=1) + "\n")
    print(f"{len(shown)} upcoming; page {'updated' if after != before else 'already right'}")
    for e in shown: print(" ", e["start"], e["venue"], e.get("price"))
    for p in problems: print("PROBLEM", p)
    sys.exit(bool(problems))
