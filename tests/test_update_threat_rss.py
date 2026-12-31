import datetime as dt
import importlib.util
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

spec = importlib.util.spec_from_file_location("rss", Path(__file__).resolve().parents[1] / "scripts/update_threat_rss.py")
rss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rss)

class BriefingTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 12, 31, 17, tzinfo=dt.timezone.utc)
        self.data = {"updated": "2026-12-31", "sourcesChecked": 5, "sourcesTotal": 5, "items": [
            {"title": "Example <&> finding", "status": "Confirmed", "date": "2026-12-30", "score": 90,
             "impact": "Check remediation evidence.", "sources": [{"name": "Advisory", "url": "https://example.org/advisory"}]},
            {"title": "Excluded claim", "status": "Unverified claim", "date": "2026-12-30", "score": 99},
            {"title": "Old report", "status": "Confirmed", "date": "2026-12-01", "score": 99}
        ]}

    def test_valid_rss_and_filtered_reports(self):
        output = rss.briefing(self.data, self.now)
        root = ET.fromstring(output)
        items = root.findall("./channel/item")
        self.assertEqual(len(items), 1)
        self.assertIn("2026-12-31", items[0].findtext("guid"))
        summary = items[0].findtext("description")
        self.assertIn("Example &lt;&amp;&gt; finding", summary)
        self.assertIn("https://example.org/advisory", summary)
        self.assertNotIn("Excluded claim", summary)
        self.assertNotIn("Old report", summary)

    def test_no_duplicate_or_early_digest(self):
        output = rss.briefing(self.data, self.now)
        self.assertIsNone(rss.briefing(self.data, self.now + dt.timedelta(hours=3), output))
        self.assertIsNone(rss.briefing(self.data, self.now - dt.timedelta(hours=3)))

    def test_no_digest_for_stale_or_failed_sources(self):
        self.assertIsNone(rss.briefing(dict(self.data, updated="2026-12-30"), self.now))
        self.assertIsNone(rss.briefing(dict(self.data, sourcesChecked=0), self.now))

    def test_next_pacific_day_has_new_guid(self):
        output = rss.briefing(self.data, self.now)
        next_day = self.now + dt.timedelta(days=1)
        updated = rss.briefing(dict(self.data, updated="2027-01-01"), next_day, output)
        self.assertIn("2027-01-01", ET.fromstring(updated).findtext("./channel/item/guid"))

if __name__ == "__main__":
    unittest.main()
