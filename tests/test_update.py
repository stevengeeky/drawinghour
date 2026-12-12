import datetime as dt, json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import update_events as u
NOW = dt.datetime(2026, 12, 12, 15, tzinfo=dt.timezone.utc)
def ld(s, e, p=0, **k): return '<script type="application/ld+json">' + json.dumps({"startDate": s, "endDate": e, "location": {"name": "Room <b>", "address": {"addressLocality": "Indianapolis"}}, "offers": [{"price": p}], **k}) + "</script>"
def ics(*ev): return "BEGIN:VCALENDAR\n" + "".join(f"BEGIN:VEVENT\nDTEND:{e}\nDESCRIPTION:at: https://luma.com/{s}\\n\nEND:VEVENT\n" for s, e in ev)
PAGE = ld("2027-02-02T18:00:00-05:00", "2027-02-02T20:00:00-05:00")
def getter(feed, **pages):
    def get(url):
        if url == u.FEED: r = feed
        elif "eventbrite" in url: r = pages.get("eb", ld("2026-12-22T18:30:00-05:00", "2026-12-22T20:30:00-05:00", 49.87))
        else: r = pages[url.rsplit("/", 1)[1]]
        if isinstance(r, Exception): raise r
        return r
    return get
class T(unittest.TestCase):
    def test_new_luma_event_appears_by_itself(self):
        ev, bad = u.collect([], NOW, getter(ics(("new1", "20270203T010000Z")), new1=PAGE))
        self.assertIn("https://luma.com/new1", [e["url"] for e in ev]); self.assertEqual(bad, [])
    def test_past_event_drops(self):
        ev, _ = u.collect([], NOW, getter(ics(("old", "20261209T003000Z"))))
        self.assertFalse([e for e in ev if "luma" in e["url"]])
    def test_outage_keeps_old_dates_and_reports(self):
        good, _ = u.collect([], NOW, getter(ics(("new1", "20270203T010000Z")), new1=PAGE))
        down = OSError("down"); ev, bad = u.collect(good, NOW, getter(down, new1=down, eb=down))
        self.assertEqual(ev, good); self.assertTrue(bad)
    def test_blocked_page_is_not_mistaken_for_no_events(self):
        _, bad = u.collect([], NOW, getter("<html>Just a moment", eb="<html>blocked")); self.assertEqual(len(bad), 3)
    def test_private_and_cancelled_stay_off(self):
        f = ics(("p", "20270203T010000Z"), ("c", "20270203T010000Z"))
        ev, _ = u.collect([], NOW, getter(f, p=PAGE + '"visibility":"private"', c=ld("2027-02-02T18:00:00-05:00", "2027-02-02T20:00:00-05:00", eventStatus="https://schema.org/EventCancelled")))
        self.assertFalse([e for e in ev if "luma" in e["url"]])
    def test_multi_date_link_is_refused(self):
        _, bad = u.collect([], NOW, getter(ics(), eb=ld("2026-12-22T18:30:00-05:00", "2027-01-05T20:30:00-05:00", 49.87))); self.assertIn("several dates", bad[0])
    def test_row_words_and_escaping(self):
        r = u.row(dict(url="https://luma.com/a", start="2026-12-13T19:00:00+00:00", end="2026-12-13T21:00:00+00:00", venue="Room <b>", city="Indianapolis", price=0))
        self.assertIn("Sun 13 December", r); self.assertIn("2 to 4 pm", r); self.assertNotIn("Room <b>", r)
    def test_missing_markers_stop(self):
        with self.assertRaises(SystemExit): u.render("<html>", [])
unittest.main()
