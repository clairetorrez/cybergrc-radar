import datetime as dt
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import update_threats as u

TODAY=dt.date(2026,12,31)
class ThreatTests(unittest.TestCase):
    def test_claim_and_confirmation(self):
        category,status,factors,_=u.classify("SafePay ransomware group claims theft of Apple data")
        self.assertEqual((category,status,factors["confidence"]),("Ransomware claim","Unverified claim",0))
        self.assertEqual(u.classify("Zoho confirms customer data breach")[1],"Reported")
        self.assertIsNone(u.classify("Sponsored cybersecurity webinar about ransomware"))
        self.assertEqual(u.classify("Microsoft zero-day exploit research")[0],"Vulnerability")
    def test_dedupe_curated_claim(self):
        items=json.loads(u.CURATED.read_text())
        apple=next(x for x in items if x["id"].startswith("apple-safepay"))
        duplicate=dict(apple,id="rss-x",title="SafePay claims breach of Apple",aliases=[],sources=[{"name":"Other","url":"https://example.com/article"}])
        merged=u.merge([apple,duplicate],TODAY)
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]["status"],"Unverified claim")
        self.assertEqual(len(merged[0]["sources"]),3)
    def test_rank_expire(self):
        ranked=u.merge(json.loads(u.CURATED.read_text()),TODAY)
        self.assertEqual(len(ranked),6)
        self.assertEqual([x["score"] for x in ranked],sorted((x["score"] for x in ranked),reverse=True))
        self.assertEqual(u.merge(ranked,dt.date(2027,3,1)),[])
    def test_rss_date_and_host(self):
        xml=b'<rss><channel><item><title>Zoho confirms customer data breach</title><link>https://bleepingcomputer.com/a</link><pubDate>Wed, 30 Dec 2026 12:00:00 GMT</pubDate></item><item><title>Apple ransomware breach</title><link>https://evil.example/a</link><pubDate>Wed, 30 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>'
        with patch.object(u,"fetch",return_value=xml):
            self.assertEqual(len(u.read_rss(u.SOURCES[1],TODAY)),1)
    def test_kev_groups(self):
        rows={"vulnerabilities":[{"vendorProject":"Vendor","product":"Management console","dateAdded":"2026-12-30","vulnerabilityName":"Authentication bypass","cveID":"CVE-2026-12345","dueDate":"2027-01-02"},{"vendorProject":"Vendor","product":"Management console","dateAdded":"2026-12-30","vulnerabilityName":"Remote code execution","cveID":"CVE-2026-12346","dueDate":"2027-01-02"}]}
        with patch.object(u,"fetch",return_value=json.dumps(rows).encode()):
            result=u.read_kev(TODAY)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["status"],"Confirmed")
        self.assertEqual(len(result[0]["cves"]),2)
if __name__=="__main__":unittest.main()
