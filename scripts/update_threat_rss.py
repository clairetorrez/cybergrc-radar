#!/usr/bin/env python3
"""Produce at most one public, source-linked RSS briefing per Pacific day."""
import datetime as dt
import html
import json
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/threat_intel.json"
DEST = ROOT / "threat-intel.xml"
SITE = "https://cybergrc-radar.vercel.app/threats.html"
FEED = "https://cybergrc-radar.vercel.app/threat-intel.xml"
PACIFIC = ZoneInfo("America/Los_Angeles")
ATOM = "http://www.w3.org/2005/Atom"


def eligible(item, today):
    try:
        age = (today - dt.date.fromisoformat(item["date"])).days
        return -1 <= age <= 2 and item["status"] in ("Confirmed", "Reported")
    except (ValueError, TypeError, KeyError):
        return False


def source_link(item):
    for source in item.get("sources", []):
        url = source.get("url", "")
        parts = urllib.parse.urlsplit(url)
        if parts.scheme == "https" and parts.hostname and not parts.username:
            return source.get("name", "Source"), url
    return "", ""


def briefing(data, now, previous=None):
    """Return new RSS bytes or None when not ready to publish."""
    local = now.astimezone(PACIFIC)
    day = local.date().isoformat()
    guid = "cybergrc-threat-daily-" + day
    if local.hour < 8:
        return None
    if data.get("updated") != now.astimezone(dt.timezone.utc).date().isoformat() or not data.get("sourcesChecked"):
        return None
    if previous:
        prev = ET.fromstring(previous)
        if prev.findtext("./channel/item/guid") == guid:
            return None
    ranked = sorted(
        (x for x in data.get("items", []) if eligible(x, local.date())),
        key=lambda x: (x.get("score", 0), x["date"]), reverse=True
    )[:5]
    e = html.escape
    parts = [
        "<p>Daily briefing: recent reports ranked by business significance. "
        + e(str(data["sourcesChecked"])) + "/" + e(str(data.get("sourcesTotal", "?"))) + " sources checked.</p>"
    ]
    if ranked:
        parts.append("<ul>")
        for x in ranked:
            name, url = source_link(x)
            line = "<li><strong>" + e(x["title"]) + "</strong> (" + e(x["status"]) + ", " + e(x["date"]) + "). "
            impact = x.get("impact", "")
            if impact:
                line += e(impact) + " "
            if url:
                line += '<a href="' + e(url, quote=True) + '">' + e(name) + '</a>'
            parts.append(line + "</li>")
        parts.append("</ul>")
    else:
        parts.append("<p>No confirmed or reported incidents met the briefing's recent-report filter.</p>")
    parts.append('<p><a href="' + SITE + '">Open the full threat intelligence dashboard</a></p>')
    ET.register_namespace("atom", ATOM)
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "CyberGRC Radar Threat Intelligence"
    ET.SubElement(channel, "link").text = SITE
    ET.SubElement(channel, "description").text = "One daily, source-linked cyber threat briefing for GRC professionals."
    ET.SubElement(channel, "language").text = "en-us"
    stamp = format_datetime(now.astimezone(dt.timezone.utc), usegmt=True)
    ET.SubElement(channel, "lastBuildDate").text = stamp
    ET.SubElement(channel, "{" + ATOM + "}link", href=FEED, rel="self", type="application/rss+xml")
    item = ET.SubElement(channel, "item")
    ET.SubElement(item, "title").text = "Daily threat intelligence briefing | " + day
    ET.SubElement(item, "link").text = SITE + "?briefing=" + day
    ET.SubElement(item, "guid", isPermaLink="false").text = guid
    ET.SubElement(item, "pubDate").text = stamp
    ET.SubElement(item, "description").text = "".join(parts)
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n"


def main():
    data = json.loads(DATA.read_text())
    previous = DEST.read_bytes() if DEST.exists() else None
    output = briefing(data, dt.datetime.now(dt.timezone.utc), previous)
    if output is not None:
        DEST.write_bytes(output)
        print("Published daily RSS briefing.")
    else:
        print("RSS briefing unchanged: not time yet, no fresh source coverage, or already published today.")


if __name__ == "__main__":
    main()
