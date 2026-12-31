import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import publish_slack_canvas as canvas

TODAY = dt.date(2026, 12, 31)
def report(id, score, status="Reported", date="2026-12-31", source="https://example.org/incident"):
    return {"id": id, "title": id, "score": score, "status": status, "date": date,
            "category": "Data breach", "summary": "Example report", "impact": "Review supplier exposure.",
            "sources": [{"name": "Original disclosure", "url": source}]}

def feed(*items):
    return {"updated": "2026-12-31", "sourcesChecked": 4, "sourcesTotal": 5, "items": list(items)}

class CanvasTests(unittest.TestCase):
    def test_rank_limit_and_status(self):
        data = feed(report("Lower", 75, "Unverified claim"), report("Higher", 95, "Confirmed"),
                    report("Expired", 99, date="2026-11-01"), *[report("Extra" + str(i), 50) for i in range(10)])
        result = canvas.format_canvas(data, TODAY)
        self.assertLess(result.index("Higher"), result.index("Lower"))
        self.assertIn("Unverified claim", result)
        self.assertNotIn("Expired", result)
        self.assertEqual(result.count("\n## "), 10)
        self.assertIn("Partial source coverage (4/5 checked)", result)

    def test_no_personal_site_links_or_branding(self):
        data = feed(report("Allowed", 80), report("Blocked", 99, source="https://cybergrc-radar.vercel.app/threats.html"),
                    report("Invalid", 99, source="javascript:alert(1)"))
        result = canvas.format_canvas(data, TODAY)
        self.assertIn("https://example.org/incident", result)
        self.assertNotIn("cybergrc-radar", result.lower())
        self.assertNotIn("Blocked", result)
        self.assertNotIn("Invalid", result)

    def test_untrusted_text_cannot_produce_slack_mentions(self):
        item = report("Example <!channel> @everyone", 85)
        result = canvas.format_canvas(feed(item), TODAY)
        self.assertNotIn("<!channel>", result)
        self.assertNotIn("@everyone", result)

    def test_only_edits_canvas_and_skips_unchanged(self):
        with tempfile.TemporaryDirectory() as d, patch.object(canvas, "slack_request", return_value={"ok": True}) as call:
            state = pathlib.Path(d) / "state.json"
            data = feed(report("Alpha", 80))
            self.assertTrue(canvas.publish(data, "xoxb-test-placeholder", "FABCDE123", state, today=TODAY))
            self.assertEqual(call.call_args.args[0], "canvases.edit")
            payload = call.call_args.args[2]
            self.assertEqual(payload["changes"][0]["operation"], "replace")
            self.assertFalse(canvas.publish(data, "xoxb-test-placeholder", "FABCDE123", state, today=TODAY))
            self.assertEqual(call.call_count, 1)
            self.assertEqual(set(json.loads(state.read_text())), {"sha256"})
            self.assertNotIn("FABCDE123", state.read_text())
            self.assertNotIn("xoxb", state.read_text())

    def test_failure_does_not_record_success(self):
        with tempfile.TemporaryDirectory() as d, patch.object(canvas, "slack_request", side_effect=RuntimeError("Slack permission denied")):
            state = pathlib.Path(d) / "state.json"
            with self.assertRaises(RuntimeError):
                canvas.publish(feed(report("Alpha", 80)), "xoxb-test-placeholder", "FABCDE123", state, today=TODAY)
            self.assertFalse(state.exists())

    def test_stale_snapshot_is_disclosed(self):
        data = feed(report("Alpha", 80))
        data["updated"] = "2026-12-28"
        self.assertIn("older than 24 hours", canvas.format_canvas(data, TODAY))

    def test_named_threat_and_claim_are_preserved(self):
        data = feed(report("d0wnp0ur exploit kit", 89), report("SafePay claims Apple engineering data theft", 75, "Unverified claim"))
        result = canvas.format_canvas(data, TODAY)
        self.assertIn("d0wnp0ur", result)
        self.assertIn("SafePay", result)
        self.assertIn("Unverified claim", result)

if __name__ == "__main__":
    unittest.main()
