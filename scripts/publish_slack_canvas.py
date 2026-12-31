#!/usr/bin/env python3
"""Publish a ranked, source-linked briefing to a dedicated Slack channel canvas."""
import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
FEED = ROOT / "data/threat_intel.json"
STATE = ROOT / "data/slack_canvas_state.json"
MAX_ITEMS = 10
MAX_DAYS = 14
MAX_SOURCES = 2
SLACK_API = "https://slack.com/api/"
STATUS = {"Confirmed", "Reported", "Unverified claim"}
CANVAS_ID = re.compile(r"^F[A-Z0-9]{5,}$")

def plain(value):
    # Remove line breaks, markup and Slack mention/link metacharacters from RSS data.
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    return re.sub(r"[\\`*_~<>{}\[\]|@]", "", value)

def source_url(value):
    try:
        url = urllib.parse.urlsplit(value)
        host = (url.hostname or "").lower()
        # No source links to personal project sites, credentials, or unsafe URL schemes.
        if url.scheme != "https" or not host or url.username or url.password:
            return None
        if host == "slack.com" or (host.endswith(".vercel.app") and "cybergrc-radar" in host) or (host == "github.com" and "/cybergrc-radar" in url.path.lower()):
            return None
        if any(c in value for c in ("\n", "\r", "<", ">", "(", ")", " ")):
            return None
        return urllib.parse.urlunsplit(url._replace(fragment=""))
    except (TypeError, ValueError):
        return None

def significance(score):
    return "Very high" if score >= 85 else "High" if score >= 65 else "Moderate" if score >= 45 else "Watch"

def safe_date(value):
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None

def format_canvas(feed, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    updated = safe_date(feed.get("updated"))
    checked = feed.get("sourcesChecked")
    total = feed.get("sourcesTotal")
    if updated is None:
        raise ValueError("Feed missing valid update date")
    if checked is None:
        coverage = "Curated starting snapshot"
    elif isinstance(checked, int) and isinstance(total, int) and checked < total:
        coverage = f"Partial source coverage ({checked}/{total} checked)"
    else:
        coverage = "Automated source refresh"
    if (today - updated).days > 1:
        coverage += " · Last successful update is older than 24 hours"
    eligible = []
    for item in feed.get("items", []):
        date = safe_date(item.get("date"))
        score = item.get("score")
        if not date or not (0 <= (today - date).days <= MAX_DAYS):
            continue
        if not isinstance(score, (int, float)) or not (0 <= score <= 100) or item.get("status") not in STATUS:
            continue
        if not item.get("title") or not item.get("impact"):
            continue
        links = [(plain(s.get("name")), source_url(s.get("url"))) for s in item.get("sources", []) if isinstance(s, dict)]
        links = [(name, url) for name, url in links if name and url][:MAX_SOURCES]
        if not links:
            continue
        eligible.append((item, date, score, links))
    eligible.sort(key=lambda row: (-row[2], -row[1].toordinal(), row[0].get("id", "")))
    eligible = eligible[:MAX_ITEMS]
    body = [
        f"Updated {updated.strftime('%b %d, %Y')} UTC · {coverage}",
        "",
        f"{len(eligible)} priority reports from the past {MAX_DAYS} days. Ordered by significance, not publication time.",
        "",
    ]
    for item, date, score, links in eligible:
        body.extend([
            f"## {int(score)}/100 · {plain(item['title'])}",
            f"{significance(score)} · {plain(item['status'])} · {date.strftime('%b %d, %Y')} · {plain(item.get('category'))}",
        ])
        if item.get("summary"):
            body.append(plain(item["summary"])[:300])
        body.append(f"**GRC relevance:** {plain(item['impact'])[:320]}")
        body.append("Sources: " + " · ".join(f"[{name}]({url})" for name, url in links))
        body.extend(["", "---", ""])
    if not eligible:
        body.append("No qualifying reports in the current window.")
    body.append("Significance = potential business impact (40), exposure scope (30), urgency (20), and evidence (10). The score is a triage aid, not CVSS or proof of compromise. Confirmed means a vendor or authoritative agency verified the event or exploitation; unverified claims remain allegations.")
    return "\n".join(body).strip() + "\n"

def slack_request(method, token, payload):
    req = urllib.request.Request(
        SLACK_API + method,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            result = json.loads(response.read(2_000_000))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Slack API HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise RuntimeError("Slack API request failed or response was invalid") from None
    if result.get("ok") is not True:
        error = re.sub(r"[^a-zA-Z0-9_\-]", "", str(result.get("error", "unknown")))[:100]
        raise RuntimeError(f"Slack {method} rejected the request: {error}")
    return result

def publish(feed, token, canvas_id, state_path=STATE, force=False, today=None):
    if not CANVAS_ID.fullmatch(canvas_id or ""):
        raise ValueError("Set SLACK_CANVAS_ID to a valid canvas file ID")
    if not token or not token.startswith("xoxb-"):
        raise ValueError("Set SLACK_BOT_TOKEN to an approved bot token")
    content = format_canvas(feed, today)
    fingerprint = hashlib.sha256((canvas_id + "\n" + content).encode()).hexdigest()
    try:
        previous = json.loads(state_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        previous = {}
    if not force and previous.get("sha256") == fingerprint:
        print("Canvas contents unchanged; no edit sent.")
        return False
    slack_request("canvases.edit", token, {"canvas_id": canvas_id, "changes": [
        {"operation": "replace", "document_content": {"type": "markdown", "markdown": content}}
    ]})
    state_path.write_text(json.dumps({"sha256": fingerprint}, indent=2) + "\n", encoding="utf-8")
    print("Dedicated intelligence canvas updated.")
    return True

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Render markdown locally; no Slack request")
    parser.add_argument("--force", action="store_true", help="Send an edit even if the digest has not changed")
    args = parser.parse_args()
    feed = json.loads(FEED.read_text(encoding="utf-8"))
    if args.preview:
        print(format_canvas(feed))
        return
    token = os.getenv("SLACK_BOT_TOKEN", "")
    if os.getenv("SLACK_CANVAS_ENABLED", "").lower() != "true":
        print("Slack publication is disabled. Review configuration before enabling.")
        return
    publish(feed, token, os.getenv("SLACK_CANVAS_ID", ""), force=args.force)

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
